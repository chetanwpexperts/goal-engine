# DBaba SQL Check

Check the SQL in your files for MySQL, MariaDB and PostgreSQL. Install it and check a query: no account, no API key.

**Where your SQL goes:** by default the query you check is sent to `solve.chetanbuilds.com`. It is not run or saved. The extension asks you once before sending the first one.

## Set up

Choose your database in `dbaba.database` (MySQL is the default). That is all.

The free service allows 50 checks a day from one network address.

### Keep your SQL on your own machine

If you run [your own DBaba](https://solve.chetanbuilds.com/self-hosted), set `dbaba.url` to it (for example `http://127.0.0.1:8765`), create a key on its **API keys** screen and run **DBaba: Set API Key**. A server on another machine needs `dbaba.allowRemote` and HTTPS. The installer supports Linux.

## Use

- **DBaba: Check this query** checks the query at the cursor.
- **DBaba: Check all queries in this file** checks every query found.
- Problems are underlined. Use the lightbulb to apply, preview or copy a correction.
- The DBaba side bar checks SQL you paste. With your own DBaba it also answers questions.

## Limits

- It checks queries that begin with SELECT, WITH, UPDATE, DELETE or INSERT, in SQL, PHP, Python, JavaScript, TypeScript and Java files.
- If DBaba cannot check a query, you are told so. It is not reported as correct.
- Queries built by joining strings may not be found.
- A check can miss mistakes. Review every correction before using it.
- The extension never runs your SQL.
