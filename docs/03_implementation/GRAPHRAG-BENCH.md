# GraphRAG-Bench и собственный code-QA eval: прогон 28.12.2026

Дополнение к `BENCH-HARNESS.md` по карточке 14j `graphrag-bench-harness`
(10/10, Enterprise `bench-harness`, partial rev 9 → срез 28.12.2026).
Адаптер — `tools/bench/run_ragraf.py`; данные — `.work/graphrag-bench/Datasets`
(`Corpus/{medical,novel}.json`, `Questions/{medical,novel}_questions.json`).

## 1. Что изменилось в адаптере

- **Повтор упавшей индексации.** `prepare` пропускал любую запись манифеста,
  включая `indexed=false`: 4 книги novel (Novel-10356, Novel-40700, Novel-4128,
  Novel-44557) остались без индекса навсегда. Теперь пропуск только при
  `indexed=true`; после исправления проиндексированы все 20 книг novel
  (и Medical — итого 21 корпус).
- **Отбор вопросов по книге.** `run_corpus` брал из общего `novel_questions.json`
  (2 010 вопросов) весь файл для каждой книги: каждая книга спрашивала бы
  вопросы соседних книг. Теперь при наличии поля `source` вопросы фильтруются
  по `corpus_name`; для Medical (один корпус) поведение прежнее.

## 2. Novel: подготовка и прогон

- `prepare --source novel`: 20 книг, 21/21 корпусов в манифесте
  (`~/.ragraf/bench-work/manifest.json`), индексация каждой 13–17 с.
- `run --source novel --limit 5 --llm --out .work/bench-graphrag-novel-deepseek`:
  20 книг × 5 вопросов = **100 вопросов**, отвечено **100/100** моделью
  `deepseek-chat` (openai; ключ из хранилища RAGRAF), средний контекст
  23 587 символов. Прокси-меры RAGRAF (не метрики GraphRAG-Bench):
  `ground_truth_token_recall` 0,794, `evidence_word_overlap` 0,780,
  дословное попадание эталона 16,0 %.
- **Официальный eval** (`Evaluation/generation_eval.py`,
  `Evaluation/retrieval_eval.py`, `--mode ollama`, судья `gemma4:12b`,
  эмбеддинги `nomic-embed-text`) на срезе **20 вопросов — по одному из каждой
  книги** (все Fact Retrieval; файл `predictions_novel20.json`):

| Метрика | Novel (20 вопросов, 20 книг) | Medical (20 вопросов, 07.12.2026) |
|---|---|---|
| `rouge_score` | 0,315 | 0,383 |
| `answer_correctness` | 0,603 | 0,680 |
| `context_relevancy` | 0,650 | 0,800 |
| `evidence_recall` | 0,575 | 0,833 |

Числа Novel и Medical сопоставимы по отвечающей модели (`deepseek-chat`) и
судье (`gemma4:12b`), но не с опубликованным лидербордом: судья слабее
GPT-класса. Полный набор 2 010 вопросов novel не прогонялся — официальный
судья на локальной модели шёл ~2 мин/вопрос; срез 20 выбран явно и назван.

## 3. Code-QA eval (собственный корпус RAGRAF)

`bench/eval.yaml` — 16 вопросов (7 определений, 2 пути вызовов, 7
возможностей), эталоны сверены с файлами. Прогон 28.12.2026, rev-2263,
`op_bench_run`, `k=5`, split `dev` (сырой ответ —
`.work/bench-graphrag-bench-harness-2026-12-28.json`):

- итог: `hit` 10, `partial` 1, `miss` 5, `unknown` 0; `hit_share` 62,5 %;
- `definition`: file_hit@1 28,6 %, file_hit@5 71,4 %, line_hit@5 14,3 %;
- `callpath`: `proven_recall` 0,50, `any_recall` 1,00;
- `feature`: hit@1 14,3 %, hit@5 57,1 %, coverage 0,333;
- бакеты рангов: 1 — 3, 2–3 — 4, 4–10 — 2, miss — 5 (всего 14).

Это тот же code-QA набор, который карточка просит как второй eval-прогон;
отдельного нового набора не заводилось — эталоны `файл:строка`/символ уже
проверяются судьями без модели.

## 4. Границы

- **19 из 21 источника GraphRAG-Bench** отсутствуют локально (в
  `.work/graphrag-bench/Datasets/Corpus` только `medical.json` и `novel.json`);
  «prepare по остальным корпусам» не выполнялся — нечего готовить.
- **Судья GPT-класса** (официальный пример) недоступен: числа сняты
  локальным `gemma4:12b` и названы как таковые.
- **Вики-репозиторий** `RAGRAF.wiki` на машине отсутствует; заготовка —
  `.work/wiki/93-GraphRag-Bench.md`.
- Полный прогон novel (2 010 вопросов) и остальных корпусов — остаток
  карточки; воспроизводится командами из `BENCH-HARNESS.md` §4.

## 5. Воспроизведение

```powershell
python tools/bench/run_ragraf.py prepare --source novel
python tools/bench/run_ragraf.py run --source novel --limit 5 --llm --out .work\bench-graphrag-novel-deepseek
# официальный eval — на срезе predictions_novel20.json:
# Evaluation.generation_eval / retrieval_eval --mode ollama --model gemma4:12b
#   --base_url http://127.0.0.1:11434 --embedding_model nomic-embed-text
#   --data_file ... --output_file ... --detailed_output
```

Свод: `.work/bench-graphrag-novel-2026-12-28.json`;
официальные ответы: `.work/eval/{generation,retrieval}_novel20_deepseek.json`.
