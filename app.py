# app.py - Relations Checker by Pawan Singh

from flask import Flask, render_template, request, redirect, url_for, session, flash
import os
import psycopg2
import psycopg2.extras

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'local-dev-fallback-key')
app.jinja_env.globals.update(enumerate=enumerate)

ADMIN_USERNAME = os.environ.get('ADMIN_USERNAME', 'admin')
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'password')

DATABASE_URL = os.environ.get('DATABASE_URL')

def get_db():
    conn = psycopg2.connect(DATABASE_URL)
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS feedback (
        id SERIAL PRIMARY KEY,
        name TEXT NOT NULL,
        message TEXT NOT NULL,
        approved INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
    conn.commit()
    cur.close()
    conn.close()

init_db()

def parse_set(input_str):
    try:
        return set(int(x.strip()) for x in input_str.split(',') if x.strip())
    except ValueError:
        return set()

def parse_relation(input_str, elements):
    relation = set()
    try:
        for pair in input_str.split(','):
            pair = pair.strip()
            if pair:
                parts = pair.split()
                if len(parts) == 2:
                    a, b = int(parts[0]), int(parts[1])
                    if a in elements and b in elements:
                        relation.add((a, b))
        return relation
    except ValueError:
        return set()

def check_reflexive(elements, relation):
    reflexive_pairs = {(a, a) for a in elements}
    missing = reflexive_pairs - relation
    return (True, reflexive_pairs) if not missing else (False, missing)

def check_symmetric(relation):
    missing = [(b, a) for a, b in relation if (b, a) not in relation and a != b]
    return (True, relation) if not missing else (False, missing)

def check_transitive(relation):
    rel_dict = {}
    for a, b in relation:
        rel_dict.setdefault(a, set()).add(b)
    missing = [(a, c) for a in rel_dict for b in list(rel_dict[a])
               for c in rel_dict.get(b, set()) if c not in rel_dict.get(a, set())]
    return (True, relation) if not missing else (False, set(missing))

def check_antisymmetric(relation):
    seen, unique = set(), []
    for a, b in relation:
        if a != b and (b, a) in relation and (a, b) not in seen:
            seen.add((a, b)); seen.add((b, a)); unique.append((a, b))
    return (True, []) if not unique else (False, unique)

def build_matrix(elements, relation):
    sorted_elements = sorted(elements)
    matrix = [[1 if (a, b) in relation else 0 for b in sorted_elements] for a in sorted_elements]
    return sorted_elements, matrix

def fetch_all(cur):
    cols = [desc[0] for desc in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]

@app.route('/', methods=['GET', 'POST'])
def index():
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT * FROM feedback WHERE approved=1 ORDER BY created_at DESC LIMIT 5')
    approved_feedback = fetch_all(cur)
    cur.close()
    conn.close()

    if request.method == 'POST':
        set_input = request.form.get('set_input', '').strip()
        rel_input = request.form.get('rel_input', '').strip()
        if not set_input:
            return render_template('index.html', error='Please enter a set of integers.', feedback=approved_feedback)
        elements = parse_set(set_input)
        if not elements:
            return render_template('index.html', error='Invalid set. Use comma-separated integers like: 1, 2, 3', feedback=approved_feedback)
        if not rel_input:
            return render_template('index.html', error='Please enter a relation.', feedback=approved_feedback)
        relation = parse_relation(rel_input, elements)
        reflexive, ref_result = check_reflexive(elements, relation)
        symmetric, sym_result = check_symmetric(relation)
        transitive, trans_result = check_transitive(relation)
        antisymmetric, anti_result = check_antisymmetric(relation)
        is_equivalence = reflexive and symmetric and transitive
        is_partial_order = reflexive and antisymmetric and transitive
        sorted_elements, matrix = build_matrix(elements, relation)
        return render_template('result.html',
            elements=sorted(elements), relation=sorted(relation),
            reflexive=reflexive, ref_result=sorted(ref_result),
            symmetric=symmetric,
            sym_result=sorted(sym_result) if isinstance(sym_result, list) else sorted(sym_result),
            transitive=transitive, trans_result=sorted(trans_result),
            antisymmetric=antisymmetric, anti_result=sorted(anti_result),
            is_equivalence=is_equivalence, is_partial_order=is_partial_order,
            sorted_elements=sorted_elements, matrix=matrix,
            feedback=approved_feedback)
    return render_template('index.html', feedback=approved_feedback)

@app.route('/submit_feedback', methods=['POST'])
def submit_feedback():
    name = request.form.get('name', '').strip()
    message = request.form.get('message', '').strip()
    if name and message:
        conn = get_db()
        cur = conn.cursor()
        cur.execute('INSERT INTO feedback (name, message) VALUES (%s, %s)', (name, message))
        conn.commit()
        cur.close()
        conn.close()
        flash('success')
    else:
        flash('error')
    return redirect(request.referrer or url_for('index'))

@app.route('/admin', methods=['GET', 'POST'])
def admin_login():
    if session.get('admin'):
        return redirect(url_for('admin_panel'))
    if request.method == 'POST':
        if request.form.get('username') == ADMIN_USERNAME and request.form.get('password') == ADMIN_PASSWORD:
            session['admin'] = True
            return redirect(url_for('admin_panel'))
        flash('Invalid credentials!', 'error')
    return render_template('admin_login.html')

@app.route('/admin/panel')
def admin_panel():
    if not session.get('admin'):
        return redirect(url_for('admin_login'))
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT * FROM feedback WHERE approved=0 ORDER BY created_at DESC')
    pending = fetch_all(cur)
    cur.execute('SELECT * FROM feedback WHERE approved=1 ORDER BY created_at DESC')
    approved = fetch_all(cur)
    cur.close()
    conn.close()
    return render_template('admin_panel.html', pending=pending, approved=approved)

@app.route('/admin/approve/<int:fid>')
def approve_feedback(fid):
    if not session.get('admin'):
        return redirect(url_for('admin_login'))
    conn = get_db()
    cur = conn.cursor()
    cur.execute('UPDATE feedback SET approved=1 WHERE id=%s', (fid,))
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for('admin_panel'))

@app.route('/admin/reject/<int:fid>')
def reject_feedback(fid):
    if not session.get('admin'):
        return redirect(url_for('admin_login'))
    conn = get_db()
    cur = conn.cursor()
    cur.execute('DELETE FROM feedback WHERE id=%s', (fid,))
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for('admin_panel'))

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin', None)
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)
