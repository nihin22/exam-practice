# Exam Practice – Data Analytics in Accounting

A practice website for the oral exam in Data Analytics in Accounting (SDU). It contains a question bank and timed exams for the data manipulation part (Excel and SQL), plus regression exams for the data interpretation part. Every question comes from the course cases, and every answer is calculated from the course data by `tools/build_site_data.py`.

- **Live site:** https://nihin22.github.io/exam-practice/
- **Content:** 96 questions (63 SQL, 33 Excel), 4 mixed exams with a timer, 3 data interpretation exams
- **Technology:** a static site (HTML, CSS, JavaScript) on GitHub Pages. SQL runs in the browser with [sql.js](https://github.com/sql-js/sql.js). No server, no accounts, no API keys.

## Added functionality: checking the student's own SQL result

On the existing Exam Studio, a student practises a SQL question by running a query in DB Browser for SQLite and comparing it with the model solution. That is weak feedback, because many different queries are correct and a model query does not tell the student whether their own result is right: `HAVING COUNT(*) >= 10` instead of `> 10` returns 1,541 rows instead of 1,515, and a missing `DESC` gives the right rows in the wrong order. My site lets the student run their query on the real course database in the browser and press “Check my result”. It compares the result set with the model query's, accepts any correct query, and says *what* is wrong (row count, missing or extra rows, a wrong calculation, wrong sorting) without revealing the expected rows. It checks 87 of the 96 questions: 54 SQL questions by result set and all 33 Excel questions by the typed answer; the nine questions on the 69 MB `movies.db` work as on the existing site. I tested it on all 54 SQL questions and 29 typical wrong queries from the cases, and all were classified correctly (`tests/`). None of the 70 AI suggestions in `IMPROVEMENTS.md` addresses whether the student's work is correct, and the AI tutor cannot: it reads the query as text and, according to `IMPROVEMENTS.md` (item 68), knows the datasets through metadata rather than by running the query, and each answer costs an API call and may vary. The check gives the same verdict every time at no cost; the tutor can still help explain why.

## Why the starting materials make this case harder than the previous cases

The previous cases gave one dataset and a precise task. Here the starting material is a whole course: four Excel cases and three SQL assignments, six databases (two of them 69 MB and 94 MB), Word instructions and a PowerPoint, and no specification of what an exam question looks like apart from the existing website. The material had to be turned into questions with one checkable answer, which exposed problems a student would otherwise inherit. For example, the PWC answer key says the longest last name has 8 characters, which is only true for the Employee table, not the Customer table. Its definition of an “album downloaded” differs from the obvious one, and the “most downloaded track” is a 256-way tie. Some P-card tasks also assume Microsoft Access features, such as currency formatting in the Property Sheet, and dates stored as text. On top of that, the large databases had to be compressed and loaded on demand so that a static website can use them at all.

## Rebuilding the data

`py tools/build_site_data.py` reads the course materials (expected in `../../From Teacher/1. ExamStudio/materials`), runs every reference query, recalculates the Excel answers and regression output, and writes `data/site-data.js`, the compressed databases and the download files. Open `tests/index.html` and `tests/ui.html` through a local web server to run the tests.
