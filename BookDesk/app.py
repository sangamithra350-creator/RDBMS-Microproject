"""Single-user circulation desk, served only on localhost."""
import datetime as dt
import json, sqlite3, sys, getpass, re
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler

root = Path(__file__).resolve().parent
oracle = '--oracle' in sys.argv
today = dt.date.today
if oracle:
    import oracledb
    user = input('Library schema username: ').strip()
    dsn = input('Host:port/service [localhost:1521/XEPDB1]: ').strip() or 'localhost:1521/XEPDB1'
    password = getpass.getpass('Oracle password: ')

def connect():
    if oracle:
        return oracledb.connect(user=user, password=password, dsn=dsn)
    db = sqlite3.connect(root/'demo.db')
    db.execute('PRAGMA foreign_keys=ON')
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='BOOK'").fetchone():
        script = '\n'.join((root/f).read_text() for f in ['schema.sql','sample.sql'])
        db.executescript('BEGIN;\n'+re.sub("DATE '", "'", script.replace('SYSDATE','CURRENT_DATE')))
    return db

def day(x):
    return dt.date.fromisoformat(str(x)[:10])

def overview(c):
    def rows(sql):
        c.execute(sql)
        return [dict(zip([k[0].lower() for k in c.description], row)) for row in c]
    books = rows("""SELECT b.book_id,b.title,b.isbn,b.category,p.name publisher,
        x.copy_id,x.shelf_location,x.status FROM book b JOIN publisher p ON
        b.publisher_id=p.publisher_id LEFT JOIN book_copy x ON x.book_id=b.book_id
        ORDER BY b.book_id DESC,x.copy_id""")
    authors = rows("""SELECT ba.book_id,a.first_name,a.last_name FROM book_author ba
        JOIN author a ON a.author_id=ba.author_id ORDER BY a.author_id""")
    for b in books:
        b['authors']=', '.join((a['first_name']+' '+(a['last_name'] or '')).strip()
                               for a in authors if a['book_id']==b['book_id'])
    loans = rows("""SELECT l.borrow_id,l.copy_id,l.member_id,m.name,b.title,l.borrow_date,
        l.due_date,r.return_date,r.fine_amount FROM borrowing l
        JOIN member m ON m.member_id=l.member_id JOIN book_copy x ON x.copy_id=l.copy_id
        JOIN book b ON b.book_id=x.book_id LEFT JOIN returns r ON r.borrow_id=l.borrow_id
        ORDER BY l.borrow_date DESC,l.borrow_id DESC""")
    for l in loans:
        for k in ['borrow_date','due_date','return_date']:
            if l[k]:
                l[k]=str(l[k])[:10]
        late=max(0,(today()-day(l['due_date'])).days)
        l['status']='Returned' if l['return_date'] else 'Overdue' if late else 'Issued'
        if not l['return_date']:
            l['fine_amount']=late*2
    return dict(mode='Oracle' if oracle else 'SQLite demo',date=today(),due=today()+dt.timedelta(days=14),
                books=books,loans=loans,members=rows('SELECT member_id,name,email,phone,membership_status FROM member ORDER BY member_id DESC'))

def change(c,d):
    def field(key,size=100):
        v=str(d.get(key,'')).strip()
        if not v or len(v)>size:
            raise ValueError('Check '+key+' (maximum '+str(size)+' characters).')
        return v
    def run(sql,*args):
        c.execute(sql,list(args))
        return c
    def new(table,key):
        # Only internal identifiers are passed here. Serialize ID allocation.
        if oracle:
            c.execute('LOCK TABLE '+table+' IN EXCLUSIVE MODE NOWAIT')
        c.execute('SELECT COALESCE(MAX('+key+'),0)+1 FROM '+table)
        return c.fetchone()[0]
    now=dt.datetime.combine(today(),dt.time()) if oracle else today().isoformat()
    action=field('action')
    if action=='member':
        run("""INSERT INTO member(member_id,name,email,phone,join_date,membership_status)
            VALUES(:1,:2,:3,:4,:5,'Active')""",new('member','member_id'),field('name'),
            field('email').lower(),field('phone',15),now)
        return 'Member registered'
    if action in ('book','copy'):
        if action=='book':
            pub=field('publisher')
            row=run('SELECT publisher_id FROM publisher WHERE LOWER(name)=LOWER(:1)',pub).fetchone()
            if row:
                pid=row[0]
            else:
                pid=new('publisher','publisher_id')
                run('INSERT INTO publisher(publisher_id,name) VALUES(:1,:2)',pid,pub)
            bid=new('book','book_id')
            run('INSERT INTO book(book_id,isbn,title,category,publisher_id) VALUES(:1,:2,:3,:4,:5)',
                bid,field('isbn',20),field('title',200),field('category',50),pid)
            first,_,last=field('author',50).partition(' ')
            row=run("""SELECT author_id FROM author WHERE first_name=:1
                AND COALESCE(last_name,'-')=:2""",first,last or '-').fetchone()
            if row:
                aid=row[0]
            else:
                aid=new('author','author_id')
                run('INSERT INTO author(author_id,first_name,last_name) VALUES(:1,:2,:3)',aid,first,last or None)
            run('INSERT INTO book_author(book_id,author_id) VALUES(:1,:2)',bid,aid)
        else:
            bid=int(field('book'))
        run("""INSERT INTO book_copy(copy_id,book_id,shelf_location,status,acquisition_date)
               VALUES(:1,:2,:3,'Available',:4)""",new('book_copy','copy_id'),bid,field('shelf',20),now)
        return 'Copy added to catalogue'
    if action=='issue':
        mid,cid=int(field('member')),int(field('copy'))
        due=dt.date.fromisoformat(field('due'))
        if due<=today():
            raise ValueError('Choose a future due date.')
        if not run("SELECT 1 FROM member WHERE member_id=:1 AND membership_status='Active'",mid).fetchone():
            raise ValueError('Select an active member.')
        if run("UPDATE book_copy SET status='Borrowed' WHERE copy_id=:1 AND status='Available'",cid).rowcount!=1 or run(
            'SELECT 1 FROM borrowing l LEFT JOIN returns r ON l.borrow_id=r.borrow_id WHERE l.copy_id=:1 AND r.borrow_id IS NULL',cid).fetchone():
            raise ValueError('Copy unavailable. Refresh the page.')
        run('INSERT INTO borrowing(borrow_id,member_id,copy_id,borrow_date,due_date) VALUES(:1,:2,:3,:4,:5)',
            new('borrowing','borrow_id'),mid,cid,now,dt.datetime.combine(due,dt.time()) if oracle else due.isoformat())
        return 'Book issued'
    if action=='return':
        lid=int(field('loan'))
        row=run("""SELECT copy_id,due_date,borrow_date FROM borrowing l WHERE borrow_id=:1
            AND NOT EXISTS (SELECT 1 FROM returns r WHERE r.borrow_id=l.borrow_id)""",lid).fetchone()
        if not row or day(row[2])>today():
            raise ValueError('No eligible loan found.')
        fine=max(0,(today()-day(row[1])).days)*2
        run('INSERT INTO returns(return_id,borrow_id,return_date,fine_amount) VALUES(:1,:2,:3,:4)',
            new('returns','return_id'),lid,now,fine)
        if run("UPDATE book_copy SET status='Available' WHERE copy_id=:1 AND status='Borrowed'",row[0]).rowcount!=1:
            raise ValueError('Check copy status in the database.')
        return 'Returned. Fine ₹'+str(fine)
    raise ValueError('Unknown operation.')

class Desk(BaseHTTPRequestHandler):
    def send(self,data,code=200,kind='application/json'):
        body=data if isinstance(data,bytes) else json.dumps(data,default=str).encode()
        self.send_response(code)
        self.send_header('Content-Type',kind+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get('Host') not in ('localhost:8080','127.0.0.1:8080'):
            return self.send_error(403)
        if self.path=='/' and self.command=='GET':
            return self.send((root/'index.html').read_bytes(),200,'text/html')
        if self.path!='/api':
            return self.send_error(404)
        db=None
        try:
            db=connect()
            c=db.cursor()
            if self.command=='POST':
                size=int(self.headers.get('Content-Length',0))
                if self.headers.get('Content-Type')!='application/json' or not 0<size<8192:
                    return self.send_error(400)
                if not oracle:
                    c.execute('BEGIN IMMEDIATE')
                msg=change(c,json.loads(self.rfile.read(size)))
                db.commit()
                data={'message':msg}
            else:
                data=overview(c)
        except ValueError as e:
            return self.send({'error':str(e)},400)
        except Exception as e:
            print(e)
            return self.send({'error':'Check duplicate ISBN or email, database connection and table structure. See terminal for details.'},409)
        finally:
            if db:
                db.close()
        self.send(data)
    do_POST=do_GET

if __name__=='__main__':
    db=connect()
    print(overview(db.cursor())['mode'],'http://127.0.0.1:8080')
    db.close()
    HTTPServer(('127.0.0.1',8080),Desk).serve_forever()
