# Growing DBaba's SQL knowledge (no Claude, no paid API)

docs -> local model (Ollama, qwen2.5-coder:7b) drafts rules -> MySQL 8.4, MariaDB 11.4, PostgreSQL 16 decide.

A drafted rule is retained as a disabled candidate only when an engine records a structural error and the corrected query runs. Schema, data and infrastructure failures do not establish a general rule. A human must review dialects, valid counterexamples (including comments and literals), and whether the fix preserves intent before setting reviewed=true and disabled=false. Automated tests complement, but do not replace, that review.

On the Mac, from the repo folder:

    python3 -m venv .kvenv && .kvenv/bin/pip install -r tools/knowledge/requirements.txt
    docker compose -f tools/knowledge/docker-compose.yml up -d
    .kvenv/bin/python tools/knowledge/harvest.py --limit 2     # quick try
    .kvenv/bin/python tools/knowledge/harvest.py               # everything in sources.json (resumes)
    git add app/knowledge/sql_rules/learned.json && git commit -m "Learned SQL rules" && git push

Add more doc pages to sources.json any time. Stop the engines: docker compose -f tools/knowledge/docker-compose.yml down

Downloaded manuals (no website, no blocking):

    # PostgreSQL PDF: only the SQL chapters (syntax, queries, types, indexes, performance)
    .kvenv/bin/python tools/knowledge/harvest.py --file ~/Downloads/postgresql-19-A4.pdf --pages 72-96,156-185,470-497,553-578
    # MySQL Reference Manual, "HTML download" from dev.mysql.com/doc, unzipped: only the query pages
    .kvenv/bin/python tools/knowledge/harvest.py --file ~/Downloads/refman-8.4-en.html-chapter --match select,join,group-by,null,union,subquer,alias,order-by,window,aggregate
