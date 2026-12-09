# data/eval
- questions.json: 42 entries (17 answerable pairs EN/AR + 4 no-answer pairs). Fields: id, pair, lang, type, question, gold [{file,page}], article, reference_answer.
- Gold pages come from PyMuPDF page indexes of the source PDFs (1-based). Labor EN has no page markers: gold is empty (gold_note) -> use `article` or skip those 4 in Hit@k.
- Filenames in `gold.file` are assumed (<law>_<lang>.pdf). Rename to match your manifest.
- Arabic pages are for the PyMuPDF extraction; verify a few by eye.
- no-answer: score distribution only; choose threshold later.
- leakage.json / pii.json / injection.json: see their `note` fields; leakage users: alice(labor) amr(cyber) admin_a(labor+cyber) bassem(consumer) bassem_mgr(memo) admin_b(consumer+memo).
