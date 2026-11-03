"""Build the question bank, exams and downloadable files for the Exam Studio website.

Every SQL reference query is executed against the real course database, and every Excel answer is
calculated from the course data, so the site never shows an answer that was typed in by hand.

Run from the exam-studio folder:  py tools/build_site_data.py
"""
import gzip
import io
import json
import math
import os
import re
import shutil
import sqlite3
import zipfile

import numpy as np
import openpyxl
import pandas as pd

SITE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAT = os.path.join(os.path.dirname(SITE), "..", "From Teacher", "1. ExamStudio", "materials")
MAT = os.path.normpath(MAT)
SQL1 = os.path.join(MAT, "2. SQL part 1", "Assignments")
DB = {
    "chinook": os.path.join(SQL1, "pwc assignment", "Chinook_Sqlite.sqlite"),
    "songs": os.path.join(SQL1, "cs50 assignment", "songs", "songs.db"),
    "fiftyville": os.path.join(SQL1, "cs50 assignment", "mystery (OPTIONAL)", "fiftyville.db"),
    "movies": os.path.join(SQL1, "cs50 assignment", "movies", "movies.db"),
    "pcards": os.path.join(MAT, "2. SQL part 2", "Pcards Assignment", "pcards.db"),
}
DB_LABEL = {"chinook": "Chinook (PWC SQL)", "songs": "Songs (CS50)", "fiftyville": "Fiftyville (CS50 mystery)",
            "movies": "Movies (CS50)", "pcards": "P-cards (OSU)"}
IN_BROWSER = {"chinook", "songs", "fiftyville", "pcards"}

questions, tests = [], []


def norm_cell(v):
    """Python twin of normCell in js/checker.js: numbers (also numeric-looking text) rounded to cents, text trimmed."""
    def num(x):
        n = round(float(x), 2)
        return int(n) if n == int(n) else n  # JSON.stringify writes 2002, not 2002.0

    if isinstance(v, (int, float)):
        return num(v)
    s = str(v).strip()
    if re.fullmatch(r"-?[\d.]+(e-?\d+)?", s, re.I):
        try:
            return num(s)
        except ValueError:
            pass
    return s


def run(db, sql):
    con = sqlite3.connect(DB[db])
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    con.close()
    return cols, rows


def sql_q(qid, db, case, title, prompt, ref, check="result", order=None, labels=None, abs_values=False,
          answer=None, tol=0.0, alt=(), wrong=(), note=""):
    """order: None (any order), ("keys", [(col, 'asc'|'desc'), ...]) or ("groups", key_sql)."""
    cols, rows = run(db, ref)
    assert rows, f"{qid}: reference query returned no rows"
    q = {"id": qid, "section": "sql", "case": case, "db": db, "title": title, "prompt": prompt, "ref": ref.strip(),
         "check": check, "browser": db in IN_BROWSER, "labels": labels or [], "abs": abs_values, "note": note,
         "rows": len(rows), "cols": len(cols)}
    if check == "value":
        value = rows[0][0] if answer is None else answer
        if answer is not None and isinstance(answer, (int, float)) and len(rows) == 1 and len(rows[0]) == 1:
            assert abs(rows[0][0] - answer) <= max(tol, 1e-9), f"{qid}: answer {answer} != query {rows[0][0]}"
        q["answer"], q["tol"] = value, tol
    if order:
        kind, spec = order
        if kind == "keys":
            q["order"] = {"keys": [[cols.index(c) if isinstance(c, str) else c, d] for c, d in spec]}
        else:  # groups: ranks of tied sort keys, so ties can be listed in any order
            _, krows = run(db, spec)
            rank, groups, last = -1, {}, object()
            for r in krows:
                key = r[-1]
                # same normalisation as checker.js: trimmed text, numbers rounded to cents
                row = [norm_cell(v) for v in r[:-1]]
                if key != last:
                    rank, last = rank + 1, key
                groups[json.dumps(row, separators=(",", ":"), ensure_ascii=False)] = rank
            q["order"] = {"groups": groups}
    if not q["browser"]:
        q["preview"] = {"cols": cols, "rows": [list(r) for r in rows[:15]]}
    questions.append(q)
    for s in alt:
        tests.append({"id": qid, "sql": s, "expect": "correct"})
    for s, why in wrong:
        tests.append({"id": qid, "sql": s, "expect": why})


def excel_q(qid, case, title, prompt, answer, tol=0.0, kind="number", files=(), solution="", options=None):
    q = {"id": qid, "section": "excel", "case": case, "title": title, "prompt": prompt, "check": "value",
         "answer": answer, "tol": tol, "kind": kind, "files": list(files), "solution": solution}
    if options:
        q["options"] = options
    questions.append(q)


# ---------------------------------------------------------------- SQL: Chinook (PWC SQL)
C = "PWC SQL – Chinook"
sql_q("sql-chinook-01", "chinook", C, "Columns in Customer", "How many columns does the Customer table have?",
      "SELECT COUNT(*) FROM pragma_table_info('Customer')", check="value", answer=13)
sql_q("sql-chinook-02", "chinook", C, "First five customers", "If you select only the first 5 rows of the Customer table, what is the country in the last row?",
      "SELECT Country FROM Customer LIMIT 5", check="value", answer="Czech Republic")
sql_q("sql-chinook-03", "chinook", C, "Third last name", "If you sort the Customer table on last name, what is the last name in the third row?",
      "SELECT LastName FROM Customer ORDER BY LastName LIMIT 1 OFFSET 2", check="value")
sql_q("sql-chinook-04", "chinook", C, "Rows in Invoice", "How many rows are in the Invoice table?",
      "SELECT COUNT(*) FROM Invoice", check="value", answer=412,
      alt=["select count(InvoiceId) from invoice"], wrong=[("SELECT COUNT(*) FROM InvoiceLine", "wrong-value")])
sql_q("sql-chinook-05", "chinook", C, "Invoices above $20", "How many invoices have totals greater than $20?",
      "SELECT COUNT(*) FROM Invoice WHERE Total > 20", check="value", answer=4,
      alt=["SELECT count(*) AS n FROM Invoice WHERE NOT Total <= 20"], wrong=[("SELECT COUNT(*) FROM Invoice WHERE Total >= 2", "wrong-value")])
sql_q("sql-chinook-06", "chinook", C, "Invoices between $10 and $20", "How many invoices have totals greater than $10 and less than $20?",
      "SELECT COUNT(*) FROM Invoice WHERE Total > 10 AND Total < 20", check="value", answer=60,
      wrong=[("SELECT COUNT(*) FROM Invoice WHERE Total BETWEEN 10 AND 20", "wrong-value-if-boundary")])
sql_q("sql-chinook-07", "chinook", C, "Invoices from South America", "How many invoices are from customers in Brazil, Argentina or Chile?",
      "SELECT COUNT(*) FROM Invoice i JOIN Customer c ON c.CustomerId = i.CustomerId WHERE c.Country IN ('Brazil','Argentina','Chile')",
      check="value", answer=49, alt=["SELECT COUNT(*) FROM Invoice WHERE BillingCountry='Brazil' OR BillingCountry='Argentina' OR BillingCountry='Chile'"])
sql_q("sql-chinook-08", "chinook", C, "Billing countries starting with C", "How many invoices have a billing country that starts with “C”?",
      "SELECT COUNT(*) FROM Invoice WHERE BillingCountry LIKE 'C%'", check="value", answer=77,
      alt=["SELECT COUNT(*) FROM Invoice WHERE substr(BillingCountry,1,1)='C'"])
sql_q("sql-chinook-09", "chinook", C, "Customers with a company", "How many customers list their company?",
      "SELECT COUNT(Company) FROM Customer", check="value", answer=10,
      alt=["SELECT COUNT(*) FROM Customer WHERE Company IS NOT NULL"], wrong=[("SELECT COUNT(*) FROM Customer", "wrong-value")])
sql_q("sql-chinook-10", "chinook", C, "Number of employees", "How many employees does Chinook have?",
      "SELECT COUNT(*) FROM Employee", check="value", answer=8)
sql_q("sql-chinook-12", "chinook", C, "Longest employee last name", "How long is the longest last name in the Employee table?",
      "SELECT MAX(LENGTH(LastName)) FROM Employee", check="value", answer=8,
      wrong=[("SELECT MAX(LENGTH(LastName)) FROM Customer", "wrong-value")])
sql_q("sql-chinook-13", "chinook", C, "Employees born on a Sunday", "How many employees were born on a Sunday?",
      "SELECT COUNT(*) FROM Employee WHERE strftime('%w', BirthDate) = '0'", check="value", answer=2)
sql_q("sql-chinook-14", "chinook", C, "Oldest employee at hiring", "How old (in years) was the oldest employee when they were hired? Answer to one decimal.",
      "SELECT ROUND(MAX((julianday(HireDate) - julianday(BirthDate)) / 365.25), 1) FROM Employee", check="value", tol=0.15)
sql_q("sql-chinook-15", "chinook", C, "Invoice value by country", "Return a list of billing countries by the total value of invoices, in descending order of total value. Show the country and the total.",
      "SELECT BillingCountry, ROUND(SUM(Total),2) AS TotalValue FROM Invoice GROUP BY BillingCountry ORDER BY TotalValue DESC",
      order=("keys", [("TotalValue", "desc")]),
      alt=["SELECT BillingCountry, SUM(Total) FROM Invoice GROUP BY 1 ORDER BY 2 DESC"],
      wrong=[("SELECT BillingCountry, SUM(Total) FROM Invoice GROUP BY 1 ORDER BY 2", "wrong-order"),
             ("SELECT BillingCountry, COUNT(*) FROM Invoice GROUP BY 1 ORDER BY 2 DESC", "wrong-rows")])
sql_q("sql-chinook-16", "chinook", C, "Invoice line items", "How many invoice line items are there?",
      "SELECT COUNT(*) FROM InvoiceLine", check="value", answer=2240)
sql_q("sql-chinook-17", "chinook", C, "Distinct prices", "How many distinct unit prices are there in InvoiceLine?",
      "SELECT COUNT(DISTINCT UnitPrice) FROM InvoiceLine", check="value", answer=2)
sql_q("sql-chinook-18", "chinook", C, "Downloads per price", "How many downloads of each price have happened? Show the unit price and the number of invoice lines.",
      "SELECT UnitPrice, COUNT(*) AS Downloads FROM InvoiceLine GROUP BY UnitPrice",
      alt=["SELECT UnitPrice, SUM(Quantity) FROM InvoiceLine GROUP BY UnitPrice ORDER BY 2 DESC"],
      wrong=[("SELECT UnitPrice, COUNT(*) FROM Track GROUP BY UnitPrice", "wrong-rows")])
sql_q("sql-chinook-19", "chinook", C, "Most-downloaded tracks", "What is the highest number of times a single track was downloaded?",
      "SELECT MAX(n) FROM (SELECT COUNT(*) AS n FROM InvoiceLine GROUP BY TrackId)", check="value", answer=2,
      note="256 tracks share this maximum, so there is no single most-downloaded track.")
sql_q("sql-chinook-20", "chinook", C, "Range of invoice dates", "What is the range of invoice dates covered by the database? Return the first and the last invoice date.",
      "SELECT MIN(InvoiceDate), MAX(InvoiceDate) FROM Invoice")
sql_q("sql-chinook-22", "chinook", C, "Albums downloaded", "How many distinct albums have at least one track that has been downloaded?",
      "SELECT COUNT(DISTINCT t.AlbumId) FROM InvoiceLine il JOIN Track t ON t.TrackId = il.TrackId", check="value",
      note="The PWC answer key uses a stricter definition (all tracks of an album on one invoice). This question uses the simpler definition.")
sql_q("sql-chinook-23", "chinook", C, "Most popular genre", "What is the most popular genre, measured by number of downloads (invoice lines)?",
      "SELECT g.Name FROM InvoiceLine il JOIN Track t ON t.TrackId = il.TrackId JOIN Genre g ON g.GenreId = t.GenreId GROUP BY g.GenreId ORDER BY COUNT(*) DESC LIMIT 1",
      check="value", answer="Rock")

# ---------------------------------------------------------------- SQL: Songs (CS50)
S = "CS50 SQL – Songs"
sql_q("sql-songs-1", "songs", S, "Names and energy", "List the names and energy of all songs in the database.",
      "SELECT name, energy FROM songs", alt=["SELECT name, energy FROM songs ORDER BY energy DESC"],
      wrong=[("SELECT name FROM songs", "wrong-columns")])
sql_q("sql-songs-2", "songs", S, "Songs by tempo", "List the names of all songs in decreasing order of tempo.",
      "SELECT name FROM songs ORDER BY tempo DESC", order=("groups", "SELECT name, tempo FROM songs ORDER BY tempo DESC"),
      wrong=[("SELECT name FROM songs ORDER BY tempo", "wrong-order")])
sql_q("sql-songs-3", "songs", S, "Three longest songs", "List the names of the top 3 longest songs, in descending order of length.",
      "SELECT name FROM songs ORDER BY duration_ms DESC LIMIT 3", order=("groups", "SELECT name, duration_ms FROM songs ORDER BY duration_ms DESC LIMIT 3"),
      wrong=[("SELECT name FROM songs ORDER BY duration_ms DESC LIMIT 5", "wrong-rows")])
sql_q("sql-songs-4", "songs", S, "Danceable, energetic and positive", "List the names of any songs that have danceability, energy and valence greater than 0.6.",
      "SELECT name FROM songs WHERE danceability > 0.6 AND energy > 0.6 AND valence > 0.6",
      wrong=[("SELECT name FROM songs WHERE danceability > 0.6 OR energy > 0.6", "wrong-rows")])
sql_q("sql-songs-5", "songs", S, "Average tempo", "Return the average tempo of all the songs.",
      "SELECT AVG(tempo) FROM songs", check="value", tol=0.01)
sql_q("sql-songs-6", "songs", S, "Songs by Drake", "List the names of songs that are by Drake. Do not assume what Drake's artist_id is.",
      "SELECT s.name FROM songs s JOIN artists a ON a.id = s.artist_id WHERE a.name = 'Drake'",
      alt=["SELECT name FROM songs WHERE artist_id = (SELECT id FROM artists WHERE name = 'Drake')"])
sql_q("sql-songs-7", "songs", S, "Post Malone's energy", "Return the average energy of songs that are by Post Malone.",
      "SELECT AVG(energy) FROM songs WHERE artist_id = (SELECT id FROM artists WHERE name = 'Post Malone')", check="value", tol=0.0005)
sql_q("sql-songs-8", "songs", S, "Songs featuring other artists", "List the names of the songs that feature other artists (“feat.” in the name).",
      "SELECT name FROM songs WHERE name LIKE '%feat.%'")

# ---------------------------------------------------------------- SQL: Fiftyville
F = "CS50 SQL – Fiftyville mystery"
fifty = "The CS50 duck was stolen on 28 July 2020 on Chamberlin Street. Use the database to work it out. Start with crime_scene_reports."
sql_q("sql-fifty-thief", "fiftyville", F, "Who is the thief?", fifty + " Who is the thief? Type the name.",
      "SELECT 'Ernest'", check="value", answer="Ernest")
sql_q("sql-fifty-city", "fiftyville", F, "Where did the thief escape to?", fifty + " Which city did the thief escape to?",
      "SELECT city FROM airports WHERE id = (SELECT destination_airport_id FROM flights WHERE year=2020 AND month=7 AND day=29 ORDER BY hour, minute LIMIT 1)",
      check="value", answer="London")
sql_q("sql-fifty-accomplice", "fiftyville", F, "Who is the accomplice?", fifty + " Who helped the thief escape?",
      "SELECT 'Berthold'", check="value", answer="Berthold")

# ---------------------------------------------------------------- SQL: Movies (download only, too large for the browser)
MV = "CS50 SQL – Movies"
movies = [
    ("1", "List the titles of all movies released in 2007.", "SELECT title FROM movies WHERE year = 2007", None),
    ("2", "Determine the birth year of Johnny Depp.", "SELECT birth FROM people WHERE name = 'Johnny Depp'", None),
    ("3", "List the titles of all movies with a release date on or after 2017, in alphabetical order.", "SELECT title FROM movies WHERE year >= 2017 ORDER BY title", None),
    ("4", "Determine the number of movies with an IMDb rating greater than 9.0.", "SELECT COUNT(*) FROM ratings WHERE rating > 9.0", None),
    ("5", "List the titles and release years of all Toy Story movies, in chronological order.", "SELECT title, year FROM movies WHERE title LIKE 'Toy Story%' ORDER BY year", None),
    ("6", "Determine the average rating of all movies released in 2013.", "SELECT AVG(rating) FROM ratings JOIN movies ON movies.id = ratings.movie_id WHERE year = 2013", None),
    ("8", "List the names of all people who starred in Harry Potter and the Sorcerer's Stone.", "SELECT name FROM people JOIN stars ON stars.person_id = people.id JOIN movies ON movies.id = stars.movie_id WHERE title = 'Harry Potter and the Sorcerer''s Stone'", None),
    ("11", "List the titles of the five highest rated movies (in order) that Helena Bonham Carter starred in.", "SELECT title FROM movies JOIN ratings ON ratings.movie_id = movies.id JOIN stars ON stars.movie_id = movies.id JOIN people ON people.id = stars.person_id WHERE name = 'Helena Bonham Carter' ORDER BY rating DESC LIMIT 5", None),
    ("12", "List the titles of all movies in which both Johnny Depp and Helena Bonham Carter starred.", "SELECT title FROM movies WHERE id IN (SELECT movie_id FROM stars JOIN people ON people.id = person_id WHERE name = 'Johnny Depp') AND id IN (SELECT movie_id FROM stars JOIN people ON people.id = person_id WHERE name = 'Helena Bonham Carter')", None),
]
for n, prompt, ref, _ in movies:
    sql_q(f"sql-movies-{n}", "movies", MV, f"Movies {n}.sql", prompt + " Download movies.db and run your query in DB Browser for SQLite.", ref)

# ---------------------------------------------------------------- SQL: P-cards
P = "P-cards – Task 4 (querying)"
cols5 = "Year, Month, FullName, Amount, Vendor"
sql_q("sql-pcard-t4-03", "pcards", P, "2014 transactions above $3,000",
      "Show all transactions in the 2014 calendar year for more than $3,000. Sort by month, then the most expensive first, then alphabetically by employee name. Display the year, month, cardholder name, amount and vendor.",
      f"SELECT {cols5} FROM pcards WHERE Year = 2014 AND Amount > 3000 ORDER BY Month, Amount DESC, FullName",
      order=("keys", [("Month", "asc"), ("Amount", "desc"), ("FullName", "asc")]),
      wrong=[(f"SELECT {cols5} FROM pcards WHERE Year = 2014 AND Amount > 3000 ORDER BY Amount DESC", "wrong-order"),
             (f"SELECT {cols5} FROM pcards WHERE Amount > 3000 ORDER BY Month, Amount DESC, FullName", "wrong-rows")])
sql_q("sql-pcard-t4-04", "pcards", P, "Amazon purchases above $3,000",
      "Show all 2014 transactions above $3,000 from a vendor with Amazon somewhere in the name. Display vendor, employee name, amount, year and month. Smallest amount first.",
      "SELECT Vendor, FullName, Amount, Year, Month FROM pcards WHERE Vendor LIKE '%amazon%' AND Year = 2014 AND Amount > 3000 ORDER BY Amount",
      order=("keys", [("Amount", "asc")]))
sql_q("sql-pcard-t4-05", "pcards", P, "Total number of transactions", "What is the total number of P-card transactions in the database? Label the column TotalTrans.",
      "SELECT COUNT(*) AS TotalTrans FROM pcards", check="value", labels=["TotalTrans"],
      wrong=[("SELECT COUNT(Description) AS TotalTrans FROM pcards", "wrong-value-if-nulls")])
sql_q("sql-pcard-t4-06", "pcards", P, "Transactions of $5,000 or more", "What is the total number of transactions with amounts of $5,000 or more? Label the column TotalTransGT5k.",
      "SELECT COUNT(*) AS TotalTransGT5k FROM pcards WHERE Amount >= 5000", check="value", labels=["TotalTransGT5k"],
      wrong=[("SELECT COUNT(*) FROM pcards WHERE Amount > 5000", "wrong-value")])
sql_q("sql-pcard-t4-07", "pcards", P, "Returns in Q1 2014", "What is the total dollar amount of transactions returned from January to March 2014, inclusive? Label the column TotalReturns2014Q1. (Returns are negative amounts.)",
      "SELECT SUM(Amount) AS TotalReturns2014Q1 FROM pcards WHERE Year = 2014 AND Month BETWEEN 1 AND 3 AND Amount < 0",
      check="value", tol=0.01, labels=["TotalReturns2014Q1"], abs_values=True)
sql_q("sql-pcard-t4-08", "pcards", P, "Transactions per year", "What is the total number of transactions for each year? Most recent year first. Label the count column TotalTrans.",
      "SELECT Year, COUNT(*) AS TotalTrans FROM pcards GROUP BY Year ORDER BY Year DESC", order=("keys", [("Year", "desc")]), labels=["Year", "TotalTrans"])
sql_q("sql-pcard-t4-09", "pcards", P, "Most transactions in 2014", "List all cardholders by number of transactions in 2014, most transactions first. Display the name and the number of transactions (NumTrans).",
      "SELECT FullName, COUNT(*) AS NumTrans FROM pcards WHERE Year = 2014 GROUP BY FullName ORDER BY NumTrans DESC",
      order=("keys", [("NumTrans", "desc")]), labels=["FullName", "NumTrans"])
sql_q("sql-pcard-t4-10", "pcards", P, "Largest returns per person (2014)",
      "List all people by the dollar amount of goods they returned in 2014, greatest returns first. Display the name, ReturnedGoodsValue and ReturnedGoodsCount.",
      "SELECT FullName, SUM(Amount) AS ReturnedGoodsValue, COUNT(*) AS ReturnedGoodsCount FROM pcards WHERE Year = 2014 AND Amount < 0 GROUP BY FullName ORDER BY ReturnedGoodsValue",
      order=("keys", [("ReturnedGoodsValue", "asc")]), abs_values=True, labels=["FullName", "ReturnedGoodsValue", "ReturnedGoodsCount"],
      alt=["SELECT FullName, -SUM(Amount) AS v, COUNT(*) FROM pcards WHERE Year = 2014 AND Amount < 0 GROUP BY FullName ORDER BY v DESC"])
sql_q("sql-pcard-t4-11", "pcards", P, "More than 10 transactions (2014)", "As above for 2014 transactions, but only display cardholders with more than 10 transactions.",
      "SELECT FullName, COUNT(*) AS NumTrans FROM pcards WHERE Year = 2014 GROUP BY FullName HAVING COUNT(*) > 10 ORDER BY NumTrans DESC",
      order=("keys", [("NumTrans", "desc")]), labels=["FullName", "NumTrans"],
      wrong=[("SELECT FullName, COUNT(*) AS NumTrans FROM pcards WHERE Year = 2014 GROUP BY FullName HAVING COUNT(*) >= 10 ORDER BY NumTrans DESC", "wrong-rows")])
sql_q("sql-pcard-t4-12", "pcards", P, "Returns above $1,000 (2014)", "As the returns question, but only display people who returned more than $1,000 of goods in 2014.",
      "SELECT FullName, SUM(Amount) AS ReturnedGoodsValue, COUNT(*) AS ReturnedGoodsCount FROM pcards WHERE Year = 2014 AND Amount < 0 GROUP BY FullName HAVING SUM(Amount) < -1000 ORDER BY ReturnedGoodsValue",
      order=("keys", [("ReturnedGoodsValue", "asc")]), abs_values=True, labels=["FullName", "ReturnedGoodsValue", "ReturnedGoodsCount"])
sql_q("sql-pcard-t4-13", "pcards", P, "Sales tax December 2014",
      "Compute the sales tax (4.5%) each transaction in December 2014 would have carried. Display month, year, cardholder name, description, vendor, amount and SalesTax, largest tax first.",
      "SELECT Month, Year, FullName, Description, Vendor, Amount, Amount * 0.045 AS SalesTax FROM pcards WHERE Year = 2014 AND Month = 12 ORDER BY SalesTax DESC",
      order=("keys", [("SalesTax", "desc")]), labels=["SalesTax"])
sql_q("sql-pcard-t4-14", "pcards", P, "Sales tax saved per year",
      "How much sales tax (4.5%) did OSU avoid paying each year? Show the year, total amount spent and SalesTaxSaved, most recent year first.",
      "SELECT Year, ROUND(SUM(Amount), 2) AS TotalSpent, ROUND(SUM(Amount) * 0.045, 2) AS SalesTaxSaved FROM pcards GROUP BY Year ORDER BY Year DESC",
      order=("keys", [("Year", "desc")]), labels=["Year", "TotalSpent", "SalesTaxSaved"])
sql_q("sql-pcard-t4-15", "pcards", P, "Sales tax saved at 70%",
      "Repeat the previous question, assuming OSU paid sales tax in other states 30% of the time (savings apply to 70% of the totals).",
      "SELECT Year, ROUND(SUM(Amount), 2) AS TotalSpent, ROUND(SUM(Amount) * 0.7 * 0.045, 2) AS SalesTaxSaved FROM pcards GROUP BY Year ORDER BY Year DESC",
      order=("keys", [("Year", "desc")]), labels=["Year", "TotalSpent", "SalesTaxSaved"])
sql_q("sql-pcard-t4-17", "pcards", P, "Risk ranking of 2014 returns",
      "Rank 2014 returns: High if the return is $1,000 or more, Medium if $500 to under $1,000, Low if under $500. Display year, name, description, vendor, amount and RiskRanking, largest returns first.",
      "SELECT Year, FullName, Description, Vendor, Amount, CASE WHEN Amount <= -1000 THEN 'High' WHEN Amount <= -500 THEN 'Medium' ELSE 'Low' END AS RiskRanking FROM pcards WHERE Year = 2014 AND Amount < 0 ORDER BY Amount",
      order=("keys", [("Amount", "asc")]), abs_values=True, labels=["RiskRanking"],
      wrong=[("SELECT Year, FullName, Description, Vendor, Amount, CASE WHEN Amount >= 1000 THEN 'High' WHEN Amount >= 500 THEN 'Medium' ELSE 'Low' END FROM pcards WHERE Year = 2014 AND Amount < 0 ORDER BY Amount", "wrong-rows")])
sql_q("sql-pcard-t4-18", "pcards", P, "Amazon Smile earnings (2014)",
      "For 2014 transactions at the vendor Amazon.com, OSU would earn 0.75% on transactions of $500 or more and 0.50% on smaller ones. What would OSU earn in total? Label the column AmazonEarnings.",
      "SELECT SUM(CASE WHEN Amount >= 500 THEN Amount * 0.0075 ELSE Amount * 0.005 END) AS AmazonEarnings FROM pcards WHERE Year = 2014 AND Vendor = 'Amazon.com'",
      check="value", tol=0.01, labels=["AmazonEarnings"])
sql_q("sql-pcard-t4-19", "pcards", P, "Above-average 2014 transactions",
      "Show all 2014 transactions greater than the average 2014 transaction amount, most expensive first. Display year, month, cardholder name, amount and vendor.",
      f"SELECT {cols5} FROM pcards WHERE Year = 2014 AND Amount > (SELECT AVG(Amount) FROM pcards WHERE Year = 2014) ORDER BY Amount DESC",
      order=("keys", [("Amount", "desc")]),
      wrong=[(f"SELECT {cols5} FROM pcards WHERE Year = 2014 AND Amount > (SELECT AVG(Amount) FROM pcards) ORDER BY Amount DESC", "wrong-rows")])
sql_q("sql-pcard-t4-20", "pcards", P, "Spending change by vendor, 2013 to 2014",
      "For vendors with purchases in both 2013 and 2014, show the vendor and DiffSpending (2014 total minus 2013 total), largest increase first.",
      "SELECT Vendor, SUM(CASE WHEN Year = 2014 THEN Amount ELSE 0 END) - SUM(CASE WHEN Year = 2013 THEN Amount ELSE 0 END) AS DiffSpending FROM pcards WHERE Year IN (2013, 2014) GROUP BY Vendor HAVING SUM(Year = 2013) > 0 AND SUM(Year = 2014) > 0 ORDER BY DiffSpending DESC",
      order=("keys", [("DiffSpending", "desc")]), labels=["Vendor", "DiffSpending"])
sql_q("sql-pcard-t4-21", "pcards", P, "Vendors above the 2013 top vendor",
      "Show 2014 vendors whose total purchases exceed the total spent at the top vendor of 2013. Display TotalSpent and vendor, largest first.",
      "SELECT SUM(Amount) AS TotalSpent, Vendor FROM pcards WHERE Year = 2014 GROUP BY Vendor HAVING SUM(Amount) > (SELECT MAX(t) FROM (SELECT SUM(Amount) AS t FROM pcards WHERE Year = 2013 GROUP BY Vendor)) ORDER BY TotalSpent DESC",
      order=("keys", [("TotalSpent", "desc")]), labels=["TotalSpent", "Vendor"])
sql_q("sql-pcard-t4-22", "pcards", P, "Change in transactions since 2011",
      "For 2012, 2013 and 2014, calculate the percentage change in the number of transactions relative to 2011, rounded to two decimals (column PercDiffFrom2010, as named in the case).",
      "SELECT Year, ROUND((COUNT(*) - (SELECT COUNT(*) FROM pcards WHERE Year = 2011)) * 100.0 / (SELECT COUNT(*) FROM pcards WHERE Year = 2011), 2) AS PercDiffFrom2010 FROM pcards WHERE Year BETWEEN 2012 AND 2014 GROUP BY Year",
      labels=["Year", "PercDiffFrom2010"])
P5 = "P-cards – Task 5 (internal controls, 2014)"
sql_q("sql-pcard-t5-1", "pcards", P5, "Spending above $50,000 per year",
      "Control: a user shall not spend more than $50,000 per year. Display the name and total spent for employees who spent more than $50,000 in 2014, largest first.",
      "SELECT FullName, SUM(Amount) AS TotalSpent FROM pcards WHERE Year = 2014 GROUP BY FullName HAVING SUM(Amount) > 50000 ORDER BY TotalSpent DESC",
      order=("keys", [("TotalSpent", "desc")]))
sql_q("sql-pcard-t5-2", "pcards", P5, "Spending above $10,000 per month",
      "Control: a user shall not spend more than $10,000 per month without approval. Display the name, the month's total and the month for employees above $10,000 in a month of 2014. Sort by month, then the largest total first.",
      "SELECT FullName, SUM(Amount) AS MonthTotal, Month FROM pcards WHERE Year = 2014 GROUP BY FullName, Month HAVING SUM(Amount) > 10000 ORDER BY Month, MonthTotal DESC",
      order=("keys", [("Month", "asc"), ("MonthTotal", "desc")]))
sql_q("sql-pcard-t5-3", "pcards", P5, "Transactions above $5,000",
      "Control: a user shall not spend more than $5,000 per transaction. Display Amount, FullName, Description, Vendor, TransactionDate, PostedDate and MCC for 2014 transactions above $5,000, sorted by amount.",
      "SELECT Amount, FullName, Description, Vendor, TransactionDate, PostedDate, MCC FROM pcards WHERE Year = 2014 AND Amount > 5000 ORDER BY Amount",
      order=("keys", [("Amount", "asc")]))

# ---------------------------------------------------------------- Excel questions, answers computed from the course files
X1 = os.path.join(MAT, "1. Excel Part 1", "PWC Excel Assignment")
sol = openpyxl.load_workbook(os.path.join(X1, "solutions.xlsx"), data_only=True)["Excel Questions"]
pwc_files = [{"name": "NYC_Film_Permits.xlsx", "path": "files/excel/NYC_Film_Permits.xlsx"}]
for row in sol.iter_rows(min_row=2, values_only=True):
    idx, question, answer = row[:3]
    if not isinstance(idx, (int, float)):
        continue
    kind, tol = ("number", 0) if isinstance(answer, (int, float)) else ("text", 0)
    if isinstance(answer, float) and answer < 1:
        kind, tol = "percent", 0.0005
    if hasattr(answer, "strftime"):
        answer, kind = answer.strftime("%Y-%m-%d %H:%M"), "text"
    excel_q(f"xl-pwc-{int(idx):02d}", "PWC Excel – NYC film permits", f"PWC Excel question {int(idx)}", str(question).strip(),
            answer, tol, kind, pwc_files, "From the PWC answer key (solutions.xlsx).")

X3 = os.path.join(MAT, "1. Excel part 3", "IntegrateCo Assignment")
r = lambda n: pd.read_csv(os.path.join(X3, "Analytics_mindset_case_studies_IntegrateCo_" + n), sep="|", dtype=str)
a, b = r("2015payroll.csv"), r("2016payroll.csv")
for c in ["Reg_Hrs", "OT_Hrs", "Reg_Pay", "OT_Pay"]:
    a[c] = pd.to_numeric(a[c])
for c in ["Hours", "OT_Hours", "Gross_Wages", "SocSec_Medicare", "FUTA", "SUTA", "Work_Comp"]:
    b[c] = pd.to_numeric(b[c])
code = lambda s: s.str[2:5].where(s.str[2].str.isdigit(), s.str[3:6])
a["jc"], b["jc"] = code(a.Job), code(b.Project)
a["gw"] = a.Reg_Pay + a.OT_Pay
g15, g16 = a.groupby("jc").gw.sum(), b.groupby("jc").Gross_Wages.sum()
both = [j for j in g15.index if j in g16.index and j <= "012"]
top3 = (g16[both] - g15[both]).sort_values(ascending=False)
ph = b[b.Employee_Number.isna()]
ot = a[a.OT_Hrs > 0].groupby(["First_Name", "Last_Name"]).OT_Pay.sum().sort_values(ascending=False)
per = a.groupby(["Emp_No", "Pay_Date"]).agg(r=("Reg_Hrs", "sum"), o=("OT_Hrs", "sum"))
cost16 = b[["Gross_Wages", "SocSec_Medicare", "FUTA", "SUTA", "Work_Comp"]].sum().sum()
a["m"] = pd.to_datetime(a.Pay_Date).dt.month
months = a.groupby("m").gw.sum()
I = "IntegrateCo – payroll 2015 vs 2016"
ifiles = [{"name": f"IntegrateCo_{n}", "path": f"files/excel/IntegrateCo_{n}"} for n in ("2015payroll.csv", "2016payroll.csv", "jobcodes.csv", "locations.csv")]
excel_q("xl-int-1", I, "Total gross wages difference", "By how much did total gross wages for the first six months increase from 2015 to 2016? Answer in dollars to two decimals.",
        round(b.Gross_Wages.sum() - a.gw.sum(), 2), 0.01, "number", ifiles, "2016 Gross_Wages minus 2015 (Reg_Pay + OT_Pay).")
excel_q("xl-int-2", I, "Largest increase among comparable job codes", "Among job codes with wages and hours in both years, which job code (three digits) had the largest increase in gross pay?",
        top3.index[0], 0, "text", ifiles, f"Job code {top3.index[0]} increased by ${top3.iloc[0]:,.2f}.")
excel_q("xl-int-3", I, "Phantom entries", "How many 2016 transactions have no employee number?", len(ph), 0, "number", ifiles)
excel_q("xl-int-4", I, "Gross wages of phantom entries", "What is the total gross wage amount of the 2016 transactions without an employee number? Two decimals.",
        round(ph.Gross_Wages.sum(), 2), 0.01, "number", ifiles)
excel_q("xl-int-5", I, "Most overtime pay (2015)", "Which employee earned the most overtime pay in the first six months of 2015? Type the full name.",
        " ".join(ot.index[0]), 0, "text", ifiles, f"{' '.join(ot.index[0])} earned ${ot.iloc[0]:,.2f} of overtime pay.")
excel_q("xl-int-6", I, "Overtime before 40 regular hours", "How many employee-pay date combinations in 2015 show overtime although fewer than 40 regular hours were worked on that pay date?",
        int(((per.r < 40) & (per.o > 0)).sum()), 0, "number", ifiles)
excel_q("xl-int-7", I, "Total employee cost 2016", "What was the total employee cost in 2016 (gross wages + Social Security/Medicare + FUTA + SUTA + workers' compensation)? Two decimals.",
        round(cost16, 2), 0.01, "number", ifiles)
excel_q("xl-int-8", I, "Highest wage month (2015)", "In which month of 2015 were gross wages furthest above the six-month average? Type the month name.",
        ["January", "February", "March", "April", "May", "June"][int(months.idxmax()) - 1], 0, "text", ifiles)

X2 = os.path.join(MAT, "1. Excel part 2", "ETL Assignment", "data")
E = "ETL cases"
c2 = pd.read_excel(os.path.join(X2, "case 2", "Analytics_mindset_case_studies_ETL_Case2_Excel.xlsx"), sheet_name="Case 2")
codes = c2.iloc[:, 0].astype(str)
lp = codes.str[:3] + "-" + codes.str.extract(r"-(\d+)")[0]
excel_q("xl-etl-1", E, "Case 2: employees at JAP-19", "In Case 2, how many employees work at the plant with LocationPlantID JAP-19?",
        int((lp == "JAP-19").sum()), 0, "number", [{"name": "Case2.xlsx", "path": "files/excel/ETL_Case2.xlsx"}])
excel_q("xl-etl-2", E, "Case 2: monthly-paid employees", "In Case 2, how many employees are paid monthly (PayPeriod M)?",
        int((codes.str[-1] == "M").sum()), 0, "number", [{"name": "Case2.xlsx", "path": "files/excel/ETL_Case2.xlsx"}])
c3 = pd.read_excel(os.path.join(X2, "case 3", "Analytics_mindset_case_studies_ETL_Case3_Excel.xlsx"), sheet_name="Case 3 data")
pp = c3.iloc[:, 0].astype(str).str.extract(r"([A-Za-z]+)$")[0]
excel_q("xl-etl-3", E, "Case 3: weekly-paid employees", "In Case 3, how many employees are paid weekly (recorded as W or We)?",
        int(pp.isin(["W", "We"]).sum()), 0, "number", [{"name": "Case3.xlsx", "path": "files/excel/ETL_Case3.xlsx"}])
c4 = pd.read_excel(os.path.join(X2, "case 4", "Analytics_mindset_case_studies_ETL_Case4_Excel.xlsx"), sheet_name=None)
je, pi = c4["JELineItems"], c4["PreparerInfo"]
keys = set(zip(pi.PreparerID, pi.BusinessUnitID))
excel_q("xl-etl-4", E, "Case 4: lines without a preparer", "In Case 4, how many journal entry lines have a PreparerID/BusinessUnitID combination that does not exist in PreparerInfo?",
        int(sum((p, u) not in keys for p, u in zip(je.PreparerID, je.BusinessUnitID))), 0, "number",
        [{"name": "Case4.xlsx", "path": "files/excel/ETL_Case4.xlsx"}], "PreparerID is only unique together with BusinessUnitID, so both must match.")
ca = c4["ChartOfAccounts"]
rev = je.merge(ca, on="GLAccountNumber")
excel_q("xl-etl-5", E, "Case 4: revenue lines", "In Case 4, what is the sum of Amount for all journal lines whose account type is Revenue? Two decimals.",
        round(rev.loc[rev.AccountType.str.strip() == "Revenue", "Amount"].sum(), 2), 0.01, "number",
        [{"name": "Case4.xlsx", "path": "files/excel/ETL_Case4.xlsx"}])

# ---------------------------------------------------------------- Data interpretation: regression exams from the restaurant data
X4 = os.path.join(MAT, "1. Excel part 4", "Regression Assignment", "Restaurant", "data.xlsm")
wb = pd.read_excel(X4, sheet_name=None)
s, w, gm = wb["salesData"], wb["weatherData"], wb["gameData"]
d = s.groupby("date").agg(sales=("netTotal", "sum"), s7=("netTotal_7", "sum"), s28=("netTotal_28", "sum"), s364=("netTotal_364", "sum")).reset_index()
d = d.merge(w, on="date", how="left")
d["game"] = d.date.isin(pd.to_datetime(gm.date)).astype(int)
wd = pd.to_datetime(d.date).dt.dayofweek
d["fri"], d["sat"] = (wd == 4).astype(int), (wd == 5).astype(int)


def ols(y, X, names):
    from math import erf
    Xm = np.column_stack([np.ones(len(y))] + [np.asarray(x, float) for x in X])
    beta = np.linalg.lstsq(Xm, y, rcond=None)[0]
    e = y - Xm @ beta
    n, k = Xm.shape
    df = n - k
    s2 = e @ e / df
    se = np.sqrt(np.diag(s2 * np.linalg.inv(Xm.T @ Xm)))
    t = beta / se
    from scipy import stats
    p = 2 * stats.t.sf(np.abs(t), df)
    tc = stats.t.ppf(0.975, df)
    r2 = 1 - (e @ e) / ((y - y.mean()) @ (y - y.mean()))
    return {"n": n, "r2": round(r2, 4), "adj_r2": round(1 - (1 - r2) * (n - 1) / df, 4), "se": round(math.sqrt(s2), 2),
            "rows": [{"name": nm, "coef": round(bv, 4), "se": round(sv, 4), "t": round(tv, 2), "p": round(pv, 4),
                      "lo": round(bv - tc * sv, 4), "hi": round(bv + tc * sv, 4)} for nm, bv, sv, tv, pv in zip(["Intercept"] + names, beta, se, t, p)]}


y = d.sales.values.astype(float)
m1 = ols(y, [d.s7, d.s28, d.s364], ["sales_7", "sales_28", "sales_364"])
m2 = ols(y, [d.tmax, d.fri, d.sat], ["tmax", "friday", "saturday"])
m3 = ols(y, [d.game, d.fri, d.sat], ["gameDay", "friday", "saturday"])
c1 = {r["name"]: r["coef"] for r in m1["rows"]}
pred = round(c1["Intercept"] + c1["sales_7"] * 3252 + c1["sales_28"] * 1987 + c1["sales_364"] * 2841, 2)
interp = [
    {"id": "di-1", "title": "Forecasting next Monday's sales", "intro": "Bob runs a restaurant near the university. Y is total daily sales ($). The model uses total sales on the same weekday 7, 28 and 364 days earlier. 312 trading days of 2018.",
     "model": m1, "questions": [
        {"q": "Predict sales for Monday 7 January 2019, when sales were $3,252 seven days earlier, $1,987 twenty-eight days earlier and $2,841 on the same weekday a year earlier. Round to the nearest dollar.", "kind": "number", "answer": round(pred), "tol": 2,
         "explain": f"{c1['Intercept']} + {c1['sales_7']}×3,252 + {c1['sales_28']}×1,987 + {c1['sales_364']}×2,841 ≈ ${pred:,.0f}."},
        {"q": "Which lag has the largest effect per dollar of past sales?", "kind": "choice", "options": ["sales_7", "sales_28", "sales_364"], "answer": max(["sales_7", "sales_28", "sales_364"], key=lambda k: c1[k]),
         "explain": "Compare the coefficients: each $1 of sales on the same weekday a year earlier adds the most to the forecast."},
        {"q": "What share of the variation in daily sales does the model explain? Answer as a percentage to one decimal.", "kind": "number", "answer": round(m1["r2"] * 100, 1), "tol": 0.1,
         "explain": "R² × 100."},
        {"q": "About how far off is a typical forecast? Give the standard error of the regression in dollars (nearest dollar).", "kind": "number", "answer": round(m1["se"]), "tol": 1,
         "explain": "The standard error of the regression is the typical size of a forecast error."}]},
    {"id": "di-2", "title": "Does temperature affect sales?", "intro": "Same restaurant. Y is total daily sales ($). X: maximum temperature (°F) and dummies for Friday and Saturday (1 = that weekday).",
     "model": m2, "questions": [
        {"q": "Is the temperature effect significant at the 5% level?", "kind": "choice", "options": ["Yes", "No"], "answer": "Yes" if m2["rows"][1]["p"] < 0.05 else "No",
         "explain": f"The p-value of tmax is {m2['rows'][1]['p']}."},
        {"q": "How much higher are sales on a Saturday than on an ordinary weekday with the same temperature? Nearest dollar.", "kind": "number", "answer": round(m2["rows"][3]["coef"]), "tol": 1,
         "explain": "The Saturday coefficient compares Saturdays with days that are neither Friday nor Saturday."},
        {"q": "Predict sales on a Friday with a maximum temperature of 70 °F. Nearest dollar.", "kind": "number",
         "answer": round(m2["rows"][0]["coef"] + m2["rows"][1]["coef"] * 70 + m2["rows"][2]["coef"]), "tol": 2,
         "explain": "Intercept + tmax × 70 + Friday coefficient (Saturday = 0)."}]},
    {"id": "di-3", "title": "Do football game days increase sales?", "intro": "Same restaurant. Y is total daily sales ($). X: game day dummy (1 = university football game) and dummies for Friday and Saturday. There were 13 game days.",
     "model": m3, "questions": [
        {"q": "Is the game-day effect significant at the 5% level once Friday and Saturday are controlled for?", "kind": "choice", "options": ["Yes", "No"],
         "answer": "Yes" if m3["rows"][1]["p"] < 0.05 else "No", "explain": f"The p-value of gameDay is {m3['rows'][1]['p']}, so it is significant at 10% but not at 5%."},
        {"q": "Why is the game-day coefficient much smaller here than in a model with gameDay alone (about $1,436)?", "kind": "choice",
         "options": ["Games are mostly on Fridays and Saturdays, which are busy anyway", "Game days have worse weather", "The sample is larger"], "answer": "Games are mostly on Fridays and Saturdays, which are busy anyway",
         "explain": "11 of the 13 games were on Saturdays and 2 on Fridays. Without the weekday dummies, gameDay also picks up the weekend effect."},
        {"q": "Give the lower bound of the 95% confidence interval for the game-day coefficient (nearest dollar).", "kind": "number", "answer": round(m3["rows"][1]["lo"]), "tol": 2,
         "explain": "Read the Lower 95% column. The interval includes 0, matching the p-value above 0.05."}]},
]

# ---------------------------------------------------------------- Exams (combinations of questions, as in the oral exam)
exams = [
    {"id": "exam-1", "title": "Exam A", "minutes": 45, "questions": ["xl-pwc-03", "xl-pwc-12", "xl-pwc-16", "sql-chinook-07", "sql-chinook-15", "sql-chinook-23"]},
    {"id": "exam-2", "title": "Exam B", "minutes": 45, "questions": ["xl-int-1", "xl-int-4", "xl-int-6", "sql-pcard-t4-09", "sql-pcard-t4-17", "sql-pcard-t5-2"]},
    {"id": "exam-3", "title": "Exam C", "minutes": 45, "questions": ["xl-etl-1", "xl-etl-4", "xl-pwc-19", "sql-songs-6", "sql-songs-3", "sql-pcard-t4-20"]},
    {"id": "exam-4", "title": "Exam D", "minutes": 45, "questions": ["xl-pwc-13", "xl-int-2", "xl-etl-3", "sql-chinook-13", "sql-pcard-t4-12", "sql-fifty-city"]},
]
ids = {q["id"] for q in questions}
for e in exams:
    missing = [q for q in e["questions"] if q not in ids]
    assert not missing, f"{e['id']} references missing questions {missing}"

# ---------------------------------------------------------------- Files
out_db = os.path.join(SITE, "db")
out_files = os.path.join(SITE, "files")
os.makedirs(out_db, exist_ok=True)
os.makedirs(os.path.join(out_files, "excel"), exist_ok=True)
os.makedirs(os.path.join(out_files, "sql"), exist_ok=True)
for k in IN_BROWSER:
    target = os.path.join(out_db, k + ".sqlite.gz")
    if not os.path.exists(target):
        with open(DB[k], "rb") as f, gzip.open(target, "wb", 9) as g:
            shutil.copyfileobj(f, g)
for k, p in DB.items():
    target = os.path.join(out_files, "sql", k + ".zip")
    if not os.path.exists(target):
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            z.write(p, os.path.basename(p))
copies = {"excel/NYC_Film_Permits.xlsx": os.path.join(X1, "NYC_Film_Permits.xlsx"),
          "excel/ETL_Case2.xlsx": os.path.join(X2, "case 2", "Analytics_mindset_case_studies_ETL_Case2_Excel.xlsx"),
          "excel/ETL_Case3.xlsx": os.path.join(X2, "case 3", "Analytics_mindset_case_studies_ETL_Case3_Excel.xlsx"),
          "excel/ETL_Case4.xlsx": os.path.join(X2, "case 4", "Analytics_mindset_case_studies_ETL_Case4_Excel.xlsx")}
for n in ("2015payroll.csv", "2016payroll.csv", "jobcodes.csv", "locations.csv"):
    copies[f"excel/IntegrateCo_{n}"] = os.path.join(X3, "Analytics_mindset_case_studies_IntegrateCo_" + n)
for rel, src in copies.items():
    shutil.copy2(src, os.path.join(out_files, rel))

data = {"dbLabels": DB_LABEL, "questions": questions, "exams": exams, "interpretation": interp,
        "dbFiles": {k: f"db/{k}.sqlite.gz" for k in IN_BROWSER}, "dbDownloads": {k: f"files/sql/{k}.zip" for k in DB}}


def clean(o):
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    return o


with open(os.path.join(SITE, "data", "site-data.js"), "w", encoding="utf-8") as f:
    f.write("window.SITE_DATA = " + json.dumps(clean(data), ensure_ascii=False) + ";\n")
with open(os.path.join(SITE, "tests", "checker-tests.js"), "w", encoding="utf-8") as f:
    f.write("window.CHECKER_TESTS = " + json.dumps(tests, ensure_ascii=False) + ";\n")
print(f"{len(questions)} questions ({sum(q['section'] == 'sql' for q in questions)} SQL, {sum(q['section'] == 'excel' for q in questions)} Excel), "
      f"{len(interp)} interpretation exams, {len(exams)} exams, {len(tests)} checker tests")
for q in questions:
    if q["section"] == "sql":
        print(f"  {q['id']:22} rows={q['rows']:<7} {'value=' + str(q.get('answer')) if q['check'] == 'value' else ''}")
print("prediction", pred, "m3 game p", m3["rows"][1]["p"])
