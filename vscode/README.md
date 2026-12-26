# DBaba SQL Check

Check the SQL in your files with your own DBaba server, for MySQL, MariaDB and PostgreSQL.

**You need an installed DBaba.** This extension does not work with the public website. See [self-hosted DBaba](https://solve.chetanbuilds.com/self-hosted).

## Set up

1. On the DBaba screen, open **API keys** and choose **Create API key**.
2. In VS Code, run **DBaba: Set API Key** and paste it.
3. Set `dbaba.url` if DBaba is not at `http://127.0.0.1:8765`. A server on another machine needs `dbaba.allowRemote` and HTTPS.
4. Choose your database in `dbaba.database`.

## Use

- **DBaba: Check this query** checks the query at the cursor.
- **DBaba: Check all queries in this file** checks every query found.
- Problems are underlined. Use the lightbulb to apply, preview or copy a correction.
- The DBaba side bar answers a question; each request starts a fresh chat.

## Limits

- It checks queries that begin with SELECT, WITH, UPDATE, DELETE or INSERT, in SQL, PHP, Python, JavaScript, TypeScript and Java files.
- If DBaba cannot check a query, you are told so. It is not reported as correct.
- Queries built by joining strings may not be found.
- A check can miss mistakes. Review every correction before using it.
- The extension never runs your SQL. Query text is sent to the DBaba server you set.
