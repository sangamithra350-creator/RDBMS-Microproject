BookDesk | Library Management System
Nithish Kumar V | 26MCR066 | MCA, Kongu Engineering College

Extract the ZIP first. Open PowerShell in the BookDesk folder.
Use Python 3.10 or newer. Replace py with python if needed.

LOCAL DEMO
  py app.py
Open http://127.0.0.1:8080 in Chrome or Edge. Keep PowerShell open.
Use Ctrl+C to stop. Demo changes stay in demo.db. With the app stopped,
rename that file to keep a backup and start a fresh demo.
The demo uses the final case study's sample records, including fixed
2026 loan dates. Overdue fines depend on your computer's date.

ORACLE XE
The app expects the eight tables in schema.sql from FINAL RDBMS CASE STUDY.
If those tables already exist, skip both SQL scripts. The earlier five-table
lab schema is different. Use a separate empty practice schema in that case.
Only in an EMPTY practice schema, from SQL*Plus in this folder run
  @schema.sql
  @sample.sql
The second script is optional and commits sample records. Use a regular
schema owner account, not SYS or SYSTEM. Exit SQL*Plus. In PowerShell run
  py -m pip install oracledb
  py app.py --oracle
Enter username, service (Enter accepts localhost:1521/XEPDB1), then password.
The password stays hidden. Open http://127.0.0.1:8080 and check for Oracle
in the header. Writes commit to that schema. Demo data stays separate.
If connection fails, check the listener, service and schema in SQL*Plus.

CLASS DEMONSTRATION
1. Add a member, then add a book with a unique ISBN. Each new title gets
   one physical copy. Add copy records for additional copies.
2. Issue the copy to the new member. The default loan is 14 days.
3. Check Catalogue for Borrowed and run in SQL*Plus in Oracle mode
   SELECT copy_id, status FROM book_copy ORDER BY copy_id;
4. Return the book in Overview. Check Loans and the now Available copy.
   SELECT borrow_id, return_date, fine_amount FROM returns ORDER BY return_id;
5. Return an overdue sample loan to demonstrate Rs 2 per late day.
   Open fines are estimates. Returns store the final amount. No payment is taken.

HOW IT WORKS
index.html uses fetch to GET /api and POST JSON actions to app.py.
Python uses bound SQL parameters, joins and one transaction per write.
PUBLISHER and AUTHOR describe BOOK via publisher_id and BOOK_AUTHOR.
BOOK_COPY tracks inventory. BORROWING links a copy to a MEMBER.
RETURNS stores each completed loan's return date and fine.
This is a single-user localhost project without authentication. Keep it local.
