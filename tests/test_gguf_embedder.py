"""GGUF-эмбеддер в RAGRAF: настройки, манифест, бэкенд и сквозной прогон.

Проверяется:
  1. Настройки: ключи GGUF есть в defaults/editable/descriptions/enums/bounds;
     validate ловит неверные значения; запись в копию конфигурации кладёт их в
     секцию embedding (как и use_gpu), read_project_settings и config.load
     читают обратно; комментарии и резервная копия сохраняются.
  2. Манифест по настоящему мини-GGUF (GGUFWriter): квант, dim 384, окно,
     токенизатор, special tokens, SHA; проекция none/external; роль-метки;
     отказ при чужой размерности, неверном pooling и отсутствии файла.
  3. Embedder с GGUF (fake llama_cpp): status/compute_status, model_name с
     #gguf и отпечатком, нормализация векторов, роль-префиксы [Q]/[D],
     усечение длинного входа, отказ без модели; реальный llama.cpp не нужен.
  4. Реальная модель (если есть в кэше): сквозная индексация временного
     корпуса пишет vec_meta.model/backend GGUF, поиск находит, статус
     показывает манифест, дрейф и контракт зелёные, op_embedder_manifest
     отдаёт сохранённый манифест и отказывает при другом кванте; при
     выключении GGUF имя модели другое и gguf-векторы не переиспользуются.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.machinery
import json
import math
import pathlib
import shutil
import sys
import tempfile
import types

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import ggufembed, ggufmanifest as gm, settings as s  # noqa: E402
from ragraf import util  # noqa: E402
from ragraf.config import ConfigError, load as load_config  # noqa: E402
from ragraf.embeddings import Embedder, EmbeddingUnavailable  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label}" + (f" — {detail}" if detail else ""))


def write_mini_gguf(path: pathlib.Path, *, dim: int = 384, window: int = 512,
                    quant: str = "Q8_0", name: str = "mini-embedder",
                    tokens: list[str] | None = None) -> bool:
    """Настоящий мини-GGUF через GGUFWriter; False — пакета gguf нет."""
    try:
        import gguf
    except Exception:  # noqa: BLE001 — тест назовёт границу
        return False
    writer = gguf.GGUFWriter(str(path), "bert")
    writer.add_name(name)
    writer.add_context_length(window)
    writer.add_embedding_length(dim)
    writer.add_tokenizer_model("bert")
    writer.add_file_type({"Q8_0": 7, "Q4_K_M": 15, "F16": 1}.get(str(quant), 7))
    writer.add_token_list(tokens or ["<s>", "hello", "</s>"])
    writer.add_bos_token_id(0)
    writer.add_eos_token_id(2)
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file()
    writer.close()
    return True


def mini_embedding(**overrides):
    base = {
        "model": "base-model",
        "dim": 384,
        "batch_size": 8,
        "gguf_enabled": True,
        "gguf_model_path": "",
        "gguf_llama_build": "b-test",
        "gguf_pooling": "mean",
        "gguf_role_prefixes": False,
        "gguf_projection": "none",
        "gguf_projection_path": "",
        "gguf_n_threads": 0,
        "gguf_n_gpu_layers": 0,
    }
    base.update(overrides)
    return types.SimpleNamespace(**base)


def test_settings() -> None:
    print("\n=== 1. Настройки GGUF и секция embedding ===")
    keys = (
        "gguf_enabled", "gguf_model_path", "gguf_llama_build", "gguf_pooling",
        "gguf_role_prefixes", "gguf_projection", "gguf_projection_path",
        "gguf_n_threads", "gguf_n_gpu_layers",
    )
    for key in keys:
        check(key in s.DEFAULTS and key in s.EDITABLE and key in s.DESCRIPTIONS,
              f"{key}: умолчание, редактируемость и пояснение")
    check(s.DEFAULTS["gguf_enabled"] is False, "gguf_enabled по умолчанию выключен")
    check(s.ENUM_KEYS.get("gguf_pooling") == ("mean", "cls", "last", "none"),
          "gguf_pooling — закрытый список", str(s.ENUM_KEYS.get("gguf_pooling")))
    check(s.ENUM_KEYS.get("gguf_projection") == ("none", "builtin", "external"),
          "gguf_projection — закрытый список")
    check(bool(s.validate({"gguf_enabled": "да"})), "не-логический gguf_enabled отклонён")
    check(bool(s.validate({"gguf_pooling": "max"})), "неверный pooling отклонён")
    check(bool(s.validate({"gguf_projection": "magic"})), "неверная проекция отклонена")
    check(bool(s.validate({"gguf_n_threads": -1})), "отрицательные потоки отклонены")
    check(not s.validate({"gguf_enabled": True, "gguf_pooling": "cls",
                          "gguf_projection": "none", "gguf_n_threads": 4}),
          "годные значения приняты")

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_gguf_settings_"))
    try:
        source = REPO / "config" / "ragraf.yaml"
        copy_path = tmp / "corpus.yaml"
        shutil.copy2(source, copy_path)
        model_text = util.to_posix(tmp / "model.gguf")
        s.write_project_settings(copy_path, {
            "gguf_enabled": True,
            "gguf_model_path": model_text,
            "gguf_pooling": "cls",
            "gguf_projection": "none",
            "gguf_n_threads": 4,
            "use_gpu": False,
        })
        after = s.read_project_settings(copy_path)
        check(after.get("gguf_enabled") is True, "gguf_enabled записан и прочитан")
        check(after.get("gguf_pooling") == "cls", "gguf_pooling записан")
        check(after.get("gguf_model_path") == model_text, "gguf_model_path записан")
        check(after.get("gguf_n_threads") == 4, "gguf_n_threads записан")
        check(after.get("use_gpu") is False, "use_gpu записан в ту же секцию")
        text = copy_path.read_text(encoding="utf-8")
        check("gguf_enabled: true" in text and "#" in text,
              "значения в конфиге, комментарии сохранены")
        check(text.count("\nembedding:") == 1 and text.count("\nindex:") == 1,
              "секции не задублированы")
        check(bool(list(tmp.glob("corpus.yaml.bak.*"))), "создана резервная копия")
        cfg = load_config(copy_path)
        check(cfg.embedding.gguf_enabled is True and cfg.embedding.gguf_pooling == "cls",
              "config.load читает GGUF из секции embedding",
              f"{cfg.embedding.gguf_enabled}/{cfg.embedding.gguf_pooling}")
        check(cfg.embedding.gguf_model_path == model_text and cfg.embedding.gguf_n_threads == 4,
              "config.load читает путь и потоки")
        check(cfg.embedding.use_gpu is False, "config.load читает use_gpu")

        # Секция index как источник (панель старого образца) тоже читается.
        root2 = tmp / "proj2"
        root2.mkdir()
        cfg2_path = tmp / "second.yaml"
        cfg2_path.write_text(
            "project: second\n"
            f"root: {util.to_posix(root2)}\n"
            "languages:\n  - python\n"
            'include:\n  - "**/*.py"\n'
            "embedding:\n  model: m\n  dim: 384\n"
            "index:\n  gguf_enabled: true\n  gguf_pooling: last\n",
            encoding="utf-8",
            newline="\n",
        )
        cfg2 = load_config(cfg2_path)
        check(cfg2.embedding.gguf_enabled is True and cfg2.embedding.gguf_pooling == "last",
              "ключи GGUF из секции index тоже доходят до конфига")
        try:
            cfg2_path.write_text(cfg2_path.read_text(encoding="utf-8") + "  gguf_pooling: max\n",
                                 encoding="utf-8", newline="\n")
            load_config(cfg2_path)
            check(False, "неверный pooling в конфиге отклонён", "исключения нет")
        except ConfigError as exc:
            check("gguf_pooling" in str(exc), "неверный pooling в конфиге отклонён", str(exc)[:80])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_manifest_artifact() -> None:
    print("\n=== 2. Манифест по настоящему мини-GGUF ===")
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_gguf_manifest_"))
    try:
        mini = tmp / "mini.gguf"
        if not write_mini_gguf(mini):
            check(True, "пакет gguf не установлен — манифест по артефакту не проверялся")
            return
        cfg = types.SimpleNamespace(
            embedding=mini_embedding(gguf_model_path=str(mini)),
            config_path=str(tmp / "cfg.yaml"),
        )
        manifest = ggufembed.manifest_for_config(cfg)
        check(gm.validate(manifest) == [], "манифест мини-GGUF валиден",
              str(gm.validate(manifest)))
        check(manifest["quant"] == "Q8_0" and manifest["dim"] == 384
              and manifest["window"] == 512,
              "квант, dim и окно взяты из файла",
              f"{manifest['quant']}/{manifest['dim']}/{manifest['window']}")
        check(manifest["tokenizer"] == "bert"
              and manifest["special_tokens"] == ["<s>", "</s>"],
              "токенизатор и special tokens взяты из файла",
              str(manifest["special_tokens"]))
        check(manifest["gguf_sha256"] == gm.sha256_file(mini),
              "SHA-256 совпал с файлом")
        check(manifest["llama_build"] == "b-test", "сборка llama.cpp из настройки")
        check(manifest["role_labels"] == {"query": "(none)", "doc": "(none)"},
              "без роль-префиксов метки не добавляются")
        check(manifest["projection_sha256"] == ggufembed.EMPTY_SHA256,
              "без projection head — хэш пустого файла, а не выдумка")
        eff = ggufembed.effective_model_name(cfg)
        check(eff.startswith("base-model#gguf:Q8_0:")
              and len(eff.rsplit(":", 1)[-1]) == 16,
              "имя модели для vec_meta несёт квант и отпечаток",
              eff)

        cfg_roles = types.SimpleNamespace(
            embedding=mini_embedding(gguf_model_path=str(mini),
                                     gguf_role_prefixes=True),
            config_path=str(tmp / "cfg.yaml"),
        )
        m_roles = ggufembed.manifest_for_config(cfg_roles)
        check(m_roles["role_labels"] == {"query": "[Q]", "doc": "[D]"},
              "роль-префиксы входят в манифест")
        check(gm.fingerprint(m_roles) != gm.fingerprint(manifest)
              and ggufembed.effective_model_name(cfg_roles) != eff,
              "роль-метки меняют отпечаток и имя модели")

        proj = tmp / "projection.bin"
        proj.write_bytes(b"projection-head-v1")
        cfg_proj = types.SimpleNamespace(
            embedding=mini_embedding(gguf_model_path=str(mini),
                                     gguf_projection="external",
                                     gguf_projection_path=str(proj)),
            config_path=str(tmp / "cfg.yaml"),
        )
        m_proj = ggufembed.manifest_for_config(cfg_proj)
        check(m_proj["projection_sha256"] == gm.sha256_file(proj),
              "внешняя projection head сверена по SHA-256")
        cfg_proj_bad = types.SimpleNamespace(
            embedding=mini_embedding(gguf_model_path=str(mini),
                                     gguf_projection="external",
                                     gguf_projection_path=str(tmp / "нет.bin")),
            config_path=str(tmp / "cfg.yaml"),
        )
        try:
            ggufembed.manifest_for_config(cfg_proj_bad)
            check(False, "нет projection head — отказ", "исключения нет")
        except ggufembed.GGUFError as exc:
            check("projection" in str(exc), "нет projection head — отказ с причиной",
                  str(exc)[:80])

        cfg_dim = types.SimpleNamespace(
            embedding=mini_embedding(gguf_model_path=str(mini), dim=768),
            config_path=str(tmp / "cfg.yaml"),
        )
        try:
            ggufembed.manifest_for_config(cfg_dim)
            check(False, "чужая размерность — отказ", "исключения нет")
        except ggufembed.GGUFError as exc:
            check("768" in str(exc), "чужая размерность — отказ с причиной", str(exc)[:80])
        cfg_pool = types.SimpleNamespace(
            embedding=mini_embedding(gguf_model_path=str(mini), gguf_pooling="max"),
            config_path=str(tmp / "cfg.yaml"),
        )
        try:
            ggufembed.manifest_for_config(cfg_pool)
            check(False, "неверный pooling — отказ", "исключения нет")
        except ggufembed.GGUFError as exc:
            check("gguf_pooling" in str(exc), "неверный pooling — отказ с причиной",
                  str(exc)[:80])
        cfg_missing = types.SimpleNamespace(
            embedding=mini_embedding(gguf_model_path=str(tmp / "нет.gguf")),
            config_path=str(tmp / "cfg.yaml"),
        )
        try:
            ggufembed.manifest_for_config(cfg_missing)
            check(False, "нет файла — отказ", "исключения нет")
        except ggufembed.GGUFError as exc:
            check("не найден" in str(exc), "нет файла — отказ с причиной", str(exc)[:80])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _fake_llama_module():
    module = types.ModuleType("llama_cpp")
    module.__spec__ = importlib.machinery.ModuleSpec("llama_cpp", None)
    module.__version__ = "fake-0.1"
    module.LLAMA_POOLING_TYPE_NONE = 0
    module.LLAMA_POOLING_TYPE_MEAN = 1
    module.LLAMA_POOLING_TYPE_CLS = 2
    module.LLAMA_POOLING_TYPE_LAST = 3
    module.created = []

    class FakeLlama:
        def __init__(self, model_path, embedding=True, n_ctx=512, n_threads=None,
                     n_gpu_layers=0, pooling_type=1, verbose=False):
            self.model_path = model_path
            self.n_ctx = n_ctx
            self.pooling_type = pooling_type
            self.inputs = []
            self.calls = 0
            module.created.append(self)

        def tokenize(self, data, add_bos=True):
            text = data.decode("utf-8", errors="ignore") if isinstance(data, (bytes, bytearray)) else str(data)
            return ([0] if add_bos else []) + [ord(ch) for ch in text]

        def detokenize(self, tokens):
            return "".join(chr(t) for t in tokens if t != 0).encode("utf-8")

        def embed(self, texts):
            self.calls += 1
            self.inputs.extend(str(t) for t in texts)
            out = []
            for text in texts:
                digest = hashlib.sha256(str(text).encode("utf-8")).digest()
                vec = [((digest[i % len(digest)] % 200) - 100) / 100.0 + 0.001
                       for i in range(384)]
                out.append(vec)  # ненормированный — Embedder обязан нормировать
            return out

    module.Llama = FakeLlama
    return module


def test_embedder_fake_backend() -> None:
    print("\n=== 3. Embedder с GGUF (fake llama_cpp) ===")
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_gguf_fake_"))
    old_mod = sys.modules.get("llama_cpp")
    try:
        mini = tmp / "mini.gguf"
        if not write_mini_gguf(mini):
            check(True, "пакет gguf не установлен — fake-бэкенд не проверялся")
            return
        cfg = types.SimpleNamespace(
            embedding=mini_embedding(gguf_model_path=str(mini)),
            config_path=str(tmp / "cfg.yaml"),
            project="fake",
            root=tmp,
        )
        fake = _fake_llama_module()
        sys.modules["llama_cpp"] = fake
        emb = Embedder(cfg, allow_download=False)
        check(emb.gguf_error == "" and emb.status().available,
              "GGUF-эмбеддер доступен с fake-рантаймом",
              f"{emb.gguf_error} / {emb.status()}")
        check("#gguf:Q8_0:" in emb.model_name,
              "имя модели несёт #gguf и отпечаток", emb.model_name)
        cs = emb.compute_status()
        check(cs.backend == "gguf-cpu" and cs.available and "GGUF" in cs.reason,
              "compute_status показывает gguf-cpu и причину", str(cs.to_dict()))
        fp = emb.backend_fingerprint()
        check(fp.startswith("gguf|device=cpu|") and "manifest=" in fp,
              "backend_fingerprint различает GGUF-манифест", fp)
        vecs = emb.embed(["привет", "мир"], role="doc")
        check(len(vecs) == 2 and len(vecs[0]) == 384,
              "векторы нужной размерности")
        norm = math.sqrt(sum(x * x for x in vecs[0]))
        check(abs(norm - 1.0) < 1e-6, "векторы L2-нормированы", str(norm))
        check(fake.created and fake.created[-1].inputs[:2] == ["привет", "мир"],
              "тексты ушли в llama_cpp без префиксов по умолчанию",
              str(fake.created[-1].inputs[:2] if fake.created else None))
        vecq = emb.embed_one("запрос", role="query")
        check(abs(math.sqrt(sum(x * x for x in vecq)) - 1.0) < 1e-6,
              "embed_one тоже нормирует")
        emb.embed(["x" * 5000], role="doc")
        check(len(fake.created[-1].inputs[-1]) <= 512,
              "длинный вход усечён до окна, а не роняет llama.cpp",
              str(len(fake.created[-1].inputs[-1])))

        cfg_roles = types.SimpleNamespace(
            embedding=mini_embedding(gguf_model_path=str(mini),
                                     gguf_role_prefixes=True),
            config_path=str(tmp / "cfg.yaml"),
            project="fake",
            root=tmp,
        )
        emb_roles = Embedder(cfg_roles, allow_download=False)
        check(emb_roles.gguf_manifest["role_labels"] == {"query": "[Q]", "doc": "[D]"},
              "включённые роль-метки в манифесте")
        emb_roles.embed(["документ"], role="doc")
        emb_roles.embed_one("вопрос", role="query")
        inputs = fake.created[-1].inputs
        check(inputs[:2] == ["[D] документ", "[Q] вопрос"],
              "роль-префиксы применены к документу и запросу", str(inputs[:2]))

        cfg_missing = types.SimpleNamespace(
            embedding=mini_embedding(gguf_model_path=str(tmp / "нет.gguf")),
            config_path=str(tmp / "cfg.yaml"),
            project="fake",
            root=tmp,
        )
        emb_bad = Embedder(cfg_missing, allow_download=False)
        check(emb_bad.status().available is False and bool(emb_bad.status().reason),
              "без файла модели статус называет причину",
              str(emb_bad.status().reason))
        check(emb_bad.model_name.endswith("#gguf"),
              "у недоступного GGUF имя помечено #gguf", emb_bad.model_name)
        check(emb_bad.cached() is False, "cached() не врёт при отсутствии файла")
        try:
            emb_bad.embed(["текст"])
            check(False, "embed без модели — отказ", "исключения нет")
        except EmbeddingUnavailable as exc:
            check("не найден" in str(exc) or "GGUF" in str(exc),
                  "embed без модели — EmbeddingUnavailable с причиной", str(exc)[:80])
    finally:
        if old_mod is None:
            sys.modules.pop("llama_cpp", None)
        else:
            sys.modules["llama_cpp"] = old_mod
        shutil.rmtree(tmp, ignore_errors=True)


def test_gpu_device_detection() -> None:
    print("\n=== 3a. GPU-слои: фактическая сборка важнее настройки ===")
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_gguf_gpu_"))
    old_mod = sys.modules.get("llama_cpp")
    old_runtime = ggufembed.gpu_runtime
    old_cache = dict(ggufembed._BACKENDS)
    try:
        mini = tmp / "mini.gguf"
        if not write_mini_gguf(mini):
            check(True, "пакет gguf не установлен — GPU-проверка не выполнялась")
            return
        fake = _fake_llama_module()
        sys.modules["llama_cpp"] = fake
        cfg = types.SimpleNamespace(
            embedding=mini_embedding(gguf_model_path=str(mini),
                                     gguf_n_gpu_layers=99),
            config_path=str(tmp / "cfg.yaml"), project="fake", root=tmp,
        )
        try:
            ggufembed.gpu_runtime = lambda: "vulkan"
            emb_vk = Embedder(cfg, allow_download=False)
            cs_vk = emb_vk.compute_status()
            check(cs_vk.backend == "gguf-gpu" and cs_vk.device == "vulkan",
                  "Vulkan-сборка: статус gguf-gpu и device=vulkan",
                  str(cs_vk.to_dict()))
            check(emb_vk.backend_fingerprint().startswith("gguf|device=vulkan|"),
                  "Vulkan-сборка: отпечаток различает device=vulkan",
                  emb_vk.backend_fingerprint())
            backend_vk = ggufembed.GGUFBackend(cfg, emb_vk.gguf_manifest, mini)
            check(backend_vk.device == "vulkan" and backend_vk.n_gpu_layers == 99,
                  "Vulkan-сборка: слои 99 передаются в llama.cpp",
                  f"{backend_vk.device}/{backend_vk.n_gpu_layers}")

            ggufembed.gpu_runtime = lambda: "cpu"
            emb_cpu = Embedder(cfg, allow_download=False)
            cs_cpu = emb_cpu.compute_status()
            check(cs_cpu.backend == "gguf-cpu" and cs_cpu.device == "cpu",
                  "CPU-сборка при n_gpu_layers=99: статус gguf-cpu, не gguf-gpu",
                  str(cs_cpu.to_dict()))
            check("без GPU" in cs_cpu.reason,
                  "CPU-сборка: причина называет отсутствие GPU", cs_cpu.reason)
            check(emb_cpu.backend_fingerprint().startswith("gguf|device=cpu|"),
                  "CPU-сборка: отпечаток device=cpu",
                  emb_cpu.backend_fingerprint())
            backend_cpu = ggufembed.GGUFBackend(cfg, emb_cpu.gguf_manifest, mini)
            check(backend_cpu.device == "cpu" and backend_cpu.n_gpu_layers == 0
                  and backend_cpu.gpu_requested,
                  "CPU-сборка: n_gpu_layers обнулён, запрос сохранён",
                  f"{backend_cpu.device}/{backend_cpu.n_gpu_layers}/{backend_cpu.gpu_requested}")
        finally:
            ggufembed.gpu_runtime = old_runtime
            ggufembed._BACKENDS.clear()
            ggufembed._BACKENDS.update(old_cache)
        runtime = ggufembed.gpu_runtime()
        check(runtime in ("cpu", "vulkan", "cuda", "metal", "hip", "gpu"),
              "фактическая сборка llama.cpp определяется", runtime)
        if runtime != "cpu":
            check(ggufembed.effective_device(1) == runtime
                  and ggufembed.effective_device(0) == "cpu",
                  "effective_device: GPU только при n_gpu_layers>0",
                  f"{ggufembed.effective_device(1)}/{ggufembed.effective_device(0)}")
    finally:
        ggufembed.gpu_runtime = old_runtime
        ggufembed._BACKENDS.clear()
        ggufembed._BACKENDS.update(old_cache)
        if old_mod is None:
            sys.modules.pop("llama_cpp", None)
        else:
            sys.modules["llama_cpp"] = old_mod
        shutil.rmtree(tmp, ignore_errors=True)


def test_optimal_settings() -> None:
    print("\n=== 3b. Автоопределение оптимальных настроек для GUI ===")
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_gguf_opt_"))
    old_runtime = ggufembed.gpu_runtime
    old_info = ggufembed.runtime_info
    old_cache = ggufembed.cache_dir
    try:
        mini = tmp / "mini.gguf"
        if not write_mini_gguf(mini):
            check(True, "пакет gguf не установлен — автоопределение не проверялось")
            return
        info = {"available": True,
                "llama_cpp": {"available": True, "version": "0.3.38"},
                "gguf": {"available": True, "version": "0.19.0"}}
        ggufembed.runtime_info = lambda: dict(info)
        try:
            ggufembed.gpu_runtime = lambda: "vulkan"
            r_vk = ggufembed.optimal_settings({"gguf_model_path": str(mini)})
            check(r_vk.get("ok") is True
                  and r_vk["values"]["gguf_enabled"] is True
                  and r_vk["values"]["gguf_n_gpu_layers"] == 99
                  and r_vk["values"]["gguf_model_path"] == str(mini),
                  "Vulkan: включение, путь модели и слои 99 предложены",
                  str(r_vk.get("values")))
            check(r_vk["detected"]["gpu_runtime"] == "vulkan"
                  and r_vk["detected"]["available"] is True,
                  "Vulkan: обнаружение названо в detected",
                  str(r_vk["detected"]))
            check(r_vk["values"]["gguf_n_threads"] == 0
                  and r_vk["values"]["gguf_pooling"] == "mean"
                  and r_vk["values"]["gguf_projection"] == "none",
                  "авто: потоки 0 (авто), mean pooling, без проекции",
                  str(r_vk["values"]))
            ggufembed.gpu_runtime = lambda: "cpu"
            r_cpu = ggufembed.optimal_settings({"gguf_model_path": str(mini)})
            check(r_cpu["values"]["gguf_n_gpu_layers"] == 0
                  and r_cpu["detected"]["gpu_runtime"] == "cpu",
                  "CPU-сборка: слоёв GPU 0", str(r_cpu["values"]))
            empty = tmp / "empty"
            empty.mkdir()
            ggufembed.cache_dir = lambda: empty
            ggufembed.runtime_info = lambda: {
                "available": False, "llama_cpp": {"available": False},
                "gguf": {"available": False}}
            r_bad = ggufembed.optimal_settings({"gguf_model_path": str(tmp / "нет.gguf")})
            check(r_bad["values"]["gguf_enabled"] is False
                  and r_bad["detected"]["available"] is False
                  and bool(r_bad["detected"]["reason"]),
                  "без рантайма/модели: не включать, причина названа",
                  str(r_bad["detected"]))
            check(set(r_bad["values"]) >= {
                "use_gpu", "gpu_min_texts", "gpu_batch_size", "gguf_enabled",
                "gguf_model_path", "gguf_llama_build", "gguf_pooling",
                "gguf_role_prefixes", "gguf_projection", "gguf_projection_path",
                "gguf_n_threads", "gguf_n_gpu_layers"},
                "автоопределение возвращает все параметры карточки")
        finally:
            ggufembed.gpu_runtime = old_runtime
            ggufembed.runtime_info = old_info
            ggufembed.cache_dir = old_cache
    finally:
        ggufembed.gpu_runtime = old_runtime
        ggufembed.runtime_info = old_info
        ggufembed.cache_dir = old_cache
        shutil.rmtree(tmp, ignore_errors=True)


def _real_model() -> pathlib.Path | None:
    env = __import__("os").environ.get("RAGRAF_GGUF_MODEL", "").strip()
    if env and pathlib.Path(env).is_file():
        return pathlib.Path(env)
    folder = ggufembed.cache_dir()
    if folder.is_dir():
        found = sorted(p for p in folder.glob("*.gguf") if p.is_file())
        if found:
            return found[0]
    return None


def test_real_gguf_end_to_end() -> None:
    print("\n=== 4. Реальная GGUF-модель: сквозной прогон ===")
    model = _real_model()
    if model is None:
        check(True, "реальная GGUF-модель не найдена — сквозной прогон не выполнялся")
        return
    try:
        import llama_cpp  # noqa: F401
    except Exception:  # noqa: BLE001
        check(True, "llama-cpp-python не установлен — сквозной прогон не выполнялся")
        return
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_gguf_e2e_"))
    try:
        (tmp / "src").mkdir()
        (tmp / "docs").mkdir()
        (tmp / "src" / "pay.py").write_text(
            "def check_license(policy):\n    return policy.discharge_ok\n", encoding="utf-8")
        (tmp / "docs" / "guide.md").write_text(
            "# Политика разряда\n\nПроверка контракта эмбеддера: политика разряда и допуск.\n",
            encoding="utf-8")
        cfg_path = tmp / "ragraf.yaml"
        cfg_path.write_text(
            "project: gguf_e2e\n"
            f"root: {util.to_posix(tmp)}\n"
            "languages:\n  - python\n  - markdown\n"
            'include:\n  - "**/*.py"\n  - "**/*.md"\n'
            'exclude:\n  - "**/.ragraf/**"\n'
            "db:\n  enabled: false\n"
            "embedding:\n"
            "  model: sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2\n"
            "  dim: 384\n  batch_size: 8\n  use_gpu: false\n"
            "  gguf_enabled: true\n"
            f"  gguf_model_path: {util.to_posix(model)}\n"
            "  gguf_pooling: mean\n  gguf_role_prefixes: false\n"
            "  gguf_projection: none\n  gguf_n_threads: 4\n"
            "index:\n  retain_revs: 2\n  batch_size: 100\n  joern_enabled: false\n"
            "  reindex_after_changes: 3\n  full_reindex_after_changes: 7\n"
            "  reindex_interval_minutes: 30\n  auto_thresholds: false\n"
            "  budget_seconds: 300\n",
            encoding="utf-8", newline="\n")
        cfg = load_config(cfg_path)
        from ragraf import store
        from ragraf.facade import Facade
        from ragraf.indexer import Indexer

        idx = Indexer(cfg, mode="full")
        try:
            report = idx.run(with_vectors=True)
        finally:
            idx.close()
        check(bool(getattr(report, "ok", False)), "индексация с GGUF прошла",
              str(getattr(report, "notes", [])[:2]))
        lv = store.connect(cfg.lexvec_db, readonly=True)
        try:
            models = [str(r[0]) for r in lv.execute(
                "SELECT DISTINCT model FROM vec_meta").fetchall()]
            backends = [str(r[0] or "") for r in lv.execute(
                "SELECT DISTINCT backend FROM vec_meta").fetchall()]
            check(len(models) == 1 and "#gguf:Q8_0:" in models[0],
                  "vec_meta.model — GGUF-имя с квантом и отпечатком", str(models))
            check(backends and backends[0].startswith("gguf|device=cpu|")
                  and "manifest=" in backends[0],
                  "vec_meta.backend — отпечаток GGUF-бэкенда", str(backends))
        finally:
            lv.close()

        fc = Facade(cfg, watch=False)
        try:
            emb_manifest = fc.embedder.gguf_manifest
            check(bool(emb_manifest) and gm.validate(emb_manifest) == [],
                  "Embedder построил валидный манифест модели")
            st = fc.op_index_status()
            res = st.get("result") or {}
            check(res.get("embedding_model") == fc.embedder.model_name
                  and "#gguf:" in str(res.get("embedding_model")),
                  "index_status называет GGUF-модель",
                  str(res.get("embedding_model")))
            gguf_state = ((res.get("embedding") or {}).get("gguf") or {})
            check(gguf_state.get("available") is True
                  and gguf_state.get("fingerprint") == gm.fingerprint(emb_manifest),
                  "index_status показывает манифест и отпечаток GGUF",
                  str(sorted(gguf_state.keys())))
            sr = fc.op_search("проверка политики разряда", limit=5)
            hits = sr.get("result") or []
            if isinstance(hits, dict):
                hits = hits.get("hits") or []
            check(bool(sr.get("found")) and len(hits) >= 1,
                  "поиск по GGUF-векторам находит документ", str(len(hits)))
            fp = __import__("ragraf.embeddrift", fromlist=["fingerprint"]).fingerprint(
                cfg, fc.embedder)
            check(fp.get("gguf_fingerprint") == gm.fingerprint(emb_manifest)
                  and fp.get("gguf_quant") == "Q8_0"
                  and fp.get("gguf_window") == int(emb_manifest["window"])
                  and fp.get("model_version") == emb_manifest["gguf_sha256"][:16],
                  "паспорт дрейфа несёт GGUF-отпечаток, квант и окно",
                  str({k: fp.get(k) for k in ("gguf_quant", "gguf_window", "model_version")}))
            dr = fc.op_embedding_drift(sample=2)
            check(bool(dr.get("found"))
                  and ((dr.get("result") or {}).get("probe") or {}).get("verdict") == "ok",
                  "проба дрейфа на GGUF-векторах — ok",
                  str((dr.get("result") or {}).get("probe") or {})[:120])
            ct = fc.op_embedding_contract(action="check", threshold=0.999)
            checks = ((ct.get("result") or {}).get("checks") or {})
            check(bool(ct.get("found"))
                  and all((checks.get(k) or {}).get("ok") is True
                          for k in ("dimension", "normalization", "determinism", "window")),
                  "контракт вывода эмбеддера на GGUF зелёный",
                  str({k: (checks.get(k) or {}).get("ok") for k in ("dimension", "normalization", "determinism", "window")}))
            stored = fc.op_embedder_manifest()
            sres = stored.get("result") or {}
            check(bool(stored.get("found")) and sres.get("valid") is True
                  and sres.get("stored") is True
                  and sres.get("manifest", {}).get("gguf_sha256") == emb_manifest["gguf_sha256"],
                  "op_embedder_manifest отдаёт сохранённый манифест GGUF",
                  str(sres.get("problems")))
            changed = dict(emb_manifest, quant="Q4_K_M")
            comp = fc.op_embedder_manifest(manifest=json.dumps(changed))
            compat = (comp.get("result") or {}).get("compatibility") or {}
            check(compat.get("compatible") is False
                  and any("переиндексируйте" in str(x) for x in comp.get("limits") or []),
                  "другой квант — отказ смешивать сборки",
                  str(compat.get("differences"))[:120])
        finally:
            fc.close()

        cfg_off = copy.deepcopy(cfg)
        cfg_off.embedding.gguf_enabled = False
        from ragraf.embeddings import Embedder as _Embedder
        emb_off = _Embedder(cfg_off, allow_download=False)
        check(emb_off.model_name == cfg.embedding.model,
              "выключение GGUF возвращает исходное имя модели", emb_off.model_name)
        lv = store.connect(cfg.lexvec_db, readonly=True)
        try:
            rows_base = lv.execute(
                "SELECT COUNT(*) FROM vec_meta WHERE model = ?",
                (emb_off.model_name,)).fetchone()[0]
            rows_gguf = lv.execute(
                "SELECT COUNT(*) FROM vec_meta WHERE model LIKE ?",
                (cfg.embedding.model + "#gguf:%",)).fetchone()[0]
            check(int(rows_base) == 0 and int(rows_gguf) > 0,
                  "gguf-векторы не переиспользуются под видом ONNX-векторов",
                  f"base={rows_base} gguf={rows_gguf}")
        finally:
            lv.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    print("=" * 70)
    print("GGUF-ЭМБЕДДЕР: НАСТРОЙКИ, МАНИФЕСТ, БЭКЕНД И ИНТЕГРАЦИЯ")
    print("=" * 70)
    for fn in (
        test_settings,
        test_manifest_artifact,
        test_embedder_fake_backend,
        test_gpu_device_detection,
        test_optimal_settings,
        test_real_gguf_end_to_end,
    ):
        fn()
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
