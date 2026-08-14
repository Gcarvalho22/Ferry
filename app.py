from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'ferryboat_aveiro_2026_secretkey')

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Por favor faça login para aceder.'
login_manager.login_message_category = 'warning'

# PythonAnywhere: base de dados na pasta do projeto
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'database', 'ferryboat.db')

# ─────────────────────────────────────────────
# BASE DE DADOS
# ─────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = get_db()
    c = conn.cursor()
    c.executescript('''
        CREATE TABLE IF NOT EXISTS utilizadores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            ativo INTEGER DEFAULT 1,
            criado_em DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS titulares (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            departamento TEXT,
            email TEXT,
            telefone TEXT,
            ativo INTEGER DEFAULT 1,
            criado_em DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS cartoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero_nfc TEXT UNIQUE NOT NULL,
            descricao TEXT,
            titular_id INTEGER,
            saldo_viagens INTEGER DEFAULT 0,
            ativo INTEGER DEFAULT 1,
            alerta_saldo_baixo INTEGER DEFAULT 4,
            criado_em DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (titular_id) REFERENCES titulares(id)
        );
        CREATE TABLE IF NOT EXISTS viagens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cartao_id INTEGER NOT NULL,
            sentido TEXT NOT NULL,
            viagens_descontadas INTEGER NOT NULL DEFAULT 2,
            observacoes TEXT,
            registado_por INTEGER NOT NULL,
            registado_em DATETIME DEFAULT CURRENT_TIMESTAMP,
            alterado_por INTEGER,
            alterado_em DATETIME,
            motivo_alteracao TEXT,
            FOREIGN KEY (cartao_id) REFERENCES cartoes(id),
            FOREIGN KEY (registado_por) REFERENCES utilizadores(id),
            FOREIGN KEY (alterado_por) REFERENCES utilizadores(id)
        );
        CREATE TABLE IF NOT EXISTS carregamentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cartao_id INTEGER NOT NULL,
            viagens_adicionadas INTEGER NOT NULL,
            saldo_antes INTEGER NOT NULL,
            saldo_depois INTEGER NOT NULL,
            observacoes TEXT,
            registado_por INTEGER NOT NULL,
            registado_em DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (cartao_id) REFERENCES cartoes(id),
            FOREIGN KEY (registado_por) REFERENCES utilizadores(id)
        );
    ''')
    admin = c.execute("SELECT id FROM utilizadores WHERE username='admin'").fetchone()
    if not admin:
        c.execute(
            "INSERT INTO utilizadores (nome, username, password_hash) VALUES (?, ?, ?)",
            ('Administrador', 'admin', generate_password_hash('admin123'))
        )
    conn.commit()
    conn.close()

# ─────────────────────────────────────────────
# MODELO DE UTILIZADOR
# ─────────────────────────────────────────────

class User(UserMixin):
    def __init__(self, id, nome, username, ativo):
        self.id = id
        self.nome = nome
        self.username = username
        self.ativo = ativo

@login_manager.user_loader
def load_user(user_id):
    conn = get_db()
    u = conn.execute("SELECT * FROM utilizadores WHERE id=?", (user_id,)).fetchone()
    conn.close()
    if u:
        return User(u['id'], u['nome'], u['username'], u['ativo'])
    return None

# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def get_alertas():
    conn = get_db()
    alertas = conn.execute('''
        SELECT c.id, c.numero_nfc, c.saldo_viagens, c.alerta_saldo_baixo,
               t.nome as titular_nome
        FROM cartoes c
        LEFT JOIN titulares t ON c.titular_id = t.id
        WHERE c.ativo = 1 AND c.saldo_viagens <= c.alerta_saldo_baixo
        ORDER BY c.saldo_viagens ASC
    ''').fetchall()
    conn.close()
    return alertas

# ─────────────────────────────────────────────
# AUTENTICAÇÃO
# ─────────────────────────────────────────────

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        conn = get_db()
        u = conn.execute("SELECT * FROM utilizadores WHERE username=? AND ativo=1", (username,)).fetchone()
        conn.close()
        if u and check_password_hash(u['password_hash'], password):
            user = User(u['id'], u['nome'], u['username'], u['ativo'])
            login_user(user)
            next_page = request.args.get('next')
            return redirect(next_page or url_for('dashboard'))
        flash('Utilizador ou password incorretos.', 'danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Sessão terminada com sucesso.', 'info')
    return redirect(url_for('login'))

# ─────────────────────────────────────────────
# DASHBOARD
# ─────────────────────────────────────────────

@app.route('/')
@login_required
def dashboard():
    conn = get_db()
    total_cartoes = conn.execute("SELECT COUNT(*) FROM cartoes WHERE ativo=1").fetchone()[0]
    total_titulares = conn.execute("SELECT COUNT(*) FROM titulares WHERE ativo=1").fetchone()[0]
    total_viagens = conn.execute("SELECT COUNT(*) FROM viagens").fetchone()[0]
    viagens_hoje = conn.execute(
        "SELECT COUNT(*) FROM viagens WHERE DATE(registado_em)=DATE('now')"
    ).fetchone()[0]
    ultimas_viagens = conn.execute('''
        SELECT v.id, v.sentido, v.viagens_descontadas, v.registado_em,
               c.numero_nfc, t.nome as titular_nome, u.nome as registado_por_nome
        FROM viagens v
        JOIN cartoes c ON v.cartao_id = c.id
        LEFT JOIN titulares t ON c.titular_id = t.id
        JOIN utilizadores u ON v.registado_por = u.id
        ORDER BY v.registado_em DESC LIMIT 10
    ''').fetchall()
    conn.close()
    alertas = get_alertas()
    return render_template('dashboard.html',
        total_cartoes=total_cartoes,
        total_titulares=total_titulares,
        total_viagens=total_viagens,
        viagens_hoje=viagens_hoje,
        ultimas_viagens=ultimas_viagens,
        alertas=alertas
    )

# ─────────────────────────────────────────────
# TITULARES
# ─────────────────────────────────────────────

@app.route('/titulares')
@login_required
def titulares():
    conn = get_db()
    lista = conn.execute('''
        SELECT t.*, COUNT(c.id) as num_cartoes
        FROM titulares t
        LEFT JOIN cartoes c ON c.titular_id = t.id AND c.ativo = 1
        WHERE t.ativo = 1
        GROUP BY t.id ORDER BY t.nome
    ''').fetchall()
    conn.close()
    return render_template('titulares.html', titulares=lista, alertas=get_alertas())

@app.route('/titulares/novo', methods=['GET', 'POST'])
@login_required
def titular_novo():
    if request.method == 'POST':
        nome = request.form.get('nome', '').strip()
        departamento = request.form.get('departamento', '').strip()
        email = request.form.get('email', '').strip()
        telefone = request.form.get('telefone', '').strip()
        if not nome:
            flash('O nome é obrigatório.', 'danger')
            return render_template('titular_form.html', titular=None, alertas=get_alertas())
        conn = get_db()
        conn.execute("INSERT INTO titulares (nome, departamento, email, telefone) VALUES (?,?,?,?)",
                     (nome, departamento, email, telefone))
        conn.commit()
        conn.close()
        flash(f'Titular "{nome}" criado com sucesso.', 'success')
        return redirect(url_for('titulares'))
    return render_template('titular_form.html', titular=None, alertas=get_alertas())

@app.route('/titulares/<int:tid>/editar', methods=['GET', 'POST'])
@login_required
def titular_editar(tid):
    conn = get_db()
    titular = conn.execute("SELECT * FROM titulares WHERE id=?", (tid,)).fetchone()
    if not titular:
        conn.close()
        flash('Titular não encontrado.', 'danger')
        return redirect(url_for('titulares'))
    if request.method == 'POST':
        nome = request.form.get('nome', '').strip()
        departamento = request.form.get('departamento', '').strip()
        email = request.form.get('email', '').strip()
        telefone = request.form.get('telefone', '').strip()
        conn.execute("UPDATE titulares SET nome=?, departamento=?, email=?, telefone=? WHERE id=?",
                     (nome, departamento, email, telefone, tid))
        conn.commit()
        conn.close()
        flash('Titular atualizado com sucesso.', 'success')
        return redirect(url_for('titulares'))
    conn.close()
    return render_template('titular_form.html', titular=titular, alertas=get_alertas())

@app.route('/titulares/<int:tid>/desativar', methods=['POST'])
@login_required
def titular_desativar(tid):
    conn = get_db()
    conn.execute("UPDATE titulares SET ativo=0 WHERE id=?", (tid,))
    conn.commit()
    conn.close()
    flash('Titular desativado.', 'info')
    return redirect(url_for('titulares'))

# ─────────────────────────────────────────────
# CARTÕES
# ─────────────────────────────────────────────

@app.route('/cartoes')
@login_required
def cartoes():
    conn = get_db()
    lista = conn.execute('''
        SELECT c.*, t.nome as titular_nome
        FROM cartoes c LEFT JOIN titulares t ON c.titular_id = t.id
        WHERE c.ativo = 1 ORDER BY c.saldo_viagens ASC, t.nome
    ''').fetchall()
    conn.close()
    return render_template('cartoes.html', cartoes=lista, alertas=get_alertas())

@app.route('/cartoes/novo', methods=['GET', 'POST'])
@login_required
def cartao_novo():
    conn = get_db()
    titulares_lista = conn.execute("SELECT * FROM titulares WHERE ativo=1 ORDER BY nome").fetchall()
    if request.method == 'POST':
        numero_nfc = request.form.get('numero_nfc', '').strip().upper()
        descricao = request.form.get('descricao', '').strip()
        titular_id = request.form.get('titular_id') or None
        saldo_inicial = int(request.form.get('saldo_inicial', 0))
        alerta = int(request.form.get('alerta_saldo_baixo', 4))
        if not numero_nfc:
            flash('O número NFC é obrigatório.', 'danger')
            return render_template('cartao_form.html', cartao=None, titulares=titulares_lista, alertas=get_alertas())
        try:
            conn.execute("INSERT INTO cartoes (numero_nfc, descricao, titular_id, saldo_viagens, alerta_saldo_baixo) VALUES (?,?,?,?,?)",
                         (numero_nfc, descricao, titular_id, saldo_inicial, alerta))
            conn.commit()
            flash(f'Cartão {numero_nfc} criado com sucesso.', 'success')
            conn.close()
            return redirect(url_for('cartoes'))
        except sqlite3.IntegrityError:
            flash('Já existe um cartão com esse número NFC.', 'danger')
    conn.close()
    return render_template('cartao_form.html', cartao=None, titulares=titulares_lista, alertas=get_alertas())

@app.route('/cartoes/<int:cid>/editar', methods=['GET', 'POST'])
@login_required
def cartao_editar(cid):
    conn = get_db()
    cartao = conn.execute("SELECT * FROM cartoes WHERE id=?", (cid,)).fetchone()
    titulares_lista = conn.execute("SELECT * FROM titulares WHERE ativo=1 ORDER BY nome").fetchall()
    if not cartao:
        conn.close()
        flash('Cartão não encontrado.', 'danger')
        return redirect(url_for('cartoes'))
    if request.method == 'POST':
        numero_nfc = request.form.get('numero_nfc', '').strip().upper()
        descricao = request.form.get('descricao', '').strip()
        titular_id = request.form.get('titular_id') or None
        alerta = int(request.form.get('alerta_saldo_baixo', 4))
        try:
            conn.execute("UPDATE cartoes SET numero_nfc=?, descricao=?, titular_id=?, alerta_saldo_baixo=? WHERE id=?",
                         (numero_nfc, descricao, titular_id, alerta, cid))
            conn.commit()
            flash('Cartão atualizado com sucesso.', 'success')
            conn.close()
            return redirect(url_for('cartoes'))
        except sqlite3.IntegrityError:
            flash('Já existe um cartão com esse número NFC.', 'danger')
    conn.close()
    return render_template('cartao_form.html', cartao=cartao, titulares=titulares_lista, alertas=get_alertas())

@app.route('/cartoes/<int:cid>/carregar', methods=['GET', 'POST'])
@login_required
def cartao_carregar(cid):
    conn = get_db()
    cartao = conn.execute('''
        SELECT c.*, t.nome as titular_nome
        FROM cartoes c LEFT JOIN titulares t ON c.titular_id = t.id WHERE c.id=?
    ''', (cid,)).fetchone()
    if not cartao:
        conn.close()
        flash('Cartão não encontrado.', 'danger')
        return redirect(url_for('cartoes'))
    if request.method == 'POST':
        viagens = int(request.form.get('viagens', 0))
        observacoes = request.form.get('observacoes', '').strip()
        if viagens <= 0:
            flash('O número de viagens deve ser positivo.', 'danger')
            return render_template('cartao_carregar.html', cartao=cartao, alertas=get_alertas())
        saldo_antes = cartao['saldo_viagens']
        saldo_depois = saldo_antes + viagens
        conn.execute("UPDATE cartoes SET saldo_viagens=? WHERE id=?", (saldo_depois, cid))
        conn.execute("INSERT INTO carregamentos (cartao_id, viagens_adicionadas, saldo_antes, saldo_depois, observacoes, registado_por) VALUES (?,?,?,?,?,?)",
                     (cid, viagens, saldo_antes, saldo_depois, observacoes, current_user.id))
        conn.commit()
        conn.close()
        flash(f'Cartão carregado com {viagens} viagens. Novo saldo: {saldo_depois}.', 'success')
        return redirect(url_for('cartoes'))
    conn.close()
    return render_template('cartao_carregar.html', cartao=cartao, alertas=get_alertas())

@app.route('/cartoes/<int:cid>/detalhe')
@login_required
def cartao_detalhe(cid):
    conn = get_db()
    cartao = conn.execute('''
        SELECT c.*, t.nome as titular_nome, t.departamento
        FROM cartoes c LEFT JOIN titulares t ON c.titular_id = t.id WHERE c.id=?
    ''', (cid,)).fetchone()
    if not cartao:
        conn.close()
        flash('Cartão não encontrado.', 'danger')
        return redirect(url_for('cartoes'))
    viagens = conn.execute('''
        SELECT v.*, u.nome as registado_por_nome, u2.nome as alterado_por_nome
        FROM viagens v
        JOIN utilizadores u ON v.registado_por = u.id
        LEFT JOIN utilizadores u2 ON v.alterado_por = u2.id
        WHERE v.cartao_id=? ORDER BY v.registado_em DESC
    ''', (cid,)).fetchall()
    carregamentos = conn.execute('''
        SELECT cr.*, u.nome as registado_por_nome
        FROM carregamentos cr JOIN utilizadores u ON cr.registado_por = u.id
        WHERE cr.cartao_id=? ORDER BY cr.registado_em DESC
    ''', (cid,)).fetchall()
    conn.close()
    return render_template('cartao_detalhe.html', cartao=cartao, viagens=viagens,
                           carregamentos=carregamentos, alertas=get_alertas())

@app.route('/cartoes/<int:cid>/desativar', methods=['POST'])
@login_required
def cartao_desativar(cid):
    conn = get_db()
    conn.execute("UPDATE cartoes SET ativo=0 WHERE id=?", (cid,))
    conn.commit()
    conn.close()
    flash('Cartão desativado.', 'info')
    return redirect(url_for('cartoes'))

# ─────────────────────────────────────────────
# VIAGENS
# ─────────────────────────────────────────────

@app.route('/viagens/registar', methods=['GET', 'POST'])
@login_required
def viagem_registar():
    conn = get_db()
    cartoes_lista = conn.execute('''
        SELECT c.*, t.nome as titular_nome
        FROM cartoes c LEFT JOIN titulares t ON c.titular_id = t.id
        WHERE c.ativo = 1 ORDER BY t.nome, c.numero_nfc
    ''').fetchall()
    if request.method == 'POST':
        cartao_id = int(request.form.get('cartao_id'))
        sentido = request.form.get('sentido')
        desconto = int(request.form.get('viagens_descontadas', 2))
        observacoes = request.form.get('observacoes', '').strip()
        cartao = conn.execute("SELECT * FROM cartoes WHERE id=?", (cartao_id,)).fetchone()
        if not cartao:
            flash('Cartão não encontrado.', 'danger')
            conn.close()
            return redirect(url_for('viagem_registar'))
        if cartao['saldo_viagens'] < desconto and desconto > 0:
            flash(f'Saldo insuficiente. O cartão tem apenas {cartao["saldo_viagens"]} viagem(ns).', 'danger')
            conn.close()
            return render_template('viagem_registar.html', cartoes=cartoes_lista, alertas=get_alertas())
        novo_saldo = cartao['saldo_viagens'] - desconto
        conn.execute("UPDATE cartoes SET saldo_viagens=? WHERE id=?", (novo_saldo, cartao_id))
        conn.execute("INSERT INTO viagens (cartao_id, sentido, viagens_descontadas, observacoes, registado_por) VALUES (?,?,?,?,?)",
                     (cartao_id, sentido, desconto, observacoes, current_user.id))
        conn.commit()
        conn.close()
        msg = f'Viagem registada. Descontadas {desconto} viagem(ns). Novo saldo: {novo_saldo}.'
        if novo_saldo <= cartao['alerta_saldo_baixo']:
            flash(msg + ' ⚠️ Saldo baixo!', 'warning')
        else:
            flash(msg, 'success')
        return redirect(url_for('dashboard'))
    conn.close()
    return render_template('viagem_registar.html', cartoes=cartoes_lista, alertas=get_alertas())

@app.route('/viagens/<int:vid>/editar', methods=['GET', 'POST'])
@login_required
def viagem_editar(vid):
    conn = get_db()
    viagem = conn.execute('''
        SELECT v.*, c.numero_nfc, c.saldo_viagens, t.nome as titular_nome
        FROM viagens v JOIN cartoes c ON v.cartao_id = c.id
        LEFT JOIN titulares t ON c.titular_id = t.id WHERE v.id=?
    ''', (vid,)).fetchone()
    if not viagem:
        conn.close()
        flash('Registo não encontrado.', 'danger')
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        novo_desconto = int(request.form.get('viagens_descontadas', viagem['viagens_descontadas']))
        motivo = request.form.get('motivo_alteracao', '').strip()
        observacoes = request.form.get('observacoes', '').strip()
        sentido = request.form.get('sentido', viagem['sentido'])
        if not motivo:
            flash('O motivo da alteração é obrigatório.', 'danger')
            conn.close()
            return render_template('viagem_editar.html', viagem=viagem, alertas=get_alertas())
        diferenca = viagem['viagens_descontadas'] - novo_desconto
        novo_saldo = viagem['saldo_viagens'] + diferenca
        conn.execute("UPDATE cartoes SET saldo_viagens=? WHERE id=?", (novo_saldo, viagem['cartao_id']))
        conn.execute('''UPDATE viagens SET viagens_descontadas=?, sentido=?, observacoes=?,
            alterado_por=?, alterado_em=CURRENT_TIMESTAMP, motivo_alteracao=? WHERE id=?''',
            (novo_desconto, sentido, observacoes, current_user.id, motivo, vid))
        conn.commit()
        conn.close()
        flash('Registo de viagem corrigido com sucesso.', 'success')
        return redirect(url_for('dashboard'))
    conn.close()
    return render_template('viagem_editar.html', viagem=viagem, alertas=get_alertas())

# ─────────────────────────────────────────────
# RELATÓRIOS
# ─────────────────────────────────────────────

@app.route('/relatorios')
@login_required
def relatorios():
    conn = get_db()
    por_titular = conn.execute('''
        SELECT t.nome, t.departamento, COUNT(v.id) as total_registos,
               SUM(v.viagens_descontadas) as total_viagens, MAX(v.registado_em) as ultima_viagem
        FROM titulares t JOIN cartoes c ON c.titular_id = t.id
        JOIN viagens v ON v.cartao_id = c.id WHERE t.ativo = 1
        GROUP BY t.id ORDER BY total_viagens DESC
    ''').fetchall()
    por_mes = conn.execute('''
        SELECT strftime('%Y-%m', registado_em) as mes,
               COUNT(*) as total_registos, SUM(viagens_descontadas) as total_viagens
        FROM viagens GROUP BY mes ORDER BY mes DESC LIMIT 6
    ''').fetchall()
    por_cartao = conn.execute('''
        SELECT c.numero_nfc, t.nome as titular_nome,
               COUNT(v.id) as total_registos, SUM(v.viagens_descontadas) as total_viagens,
               c.saldo_viagens
        FROM cartoes c LEFT JOIN titulares t ON c.titular_id = t.id
        LEFT JOIN viagens v ON v.cartao_id = c.id
        WHERE c.ativo = 1 GROUP BY c.id ORDER BY total_viagens DESC
    ''').fetchall()
    conn.close()
    return render_template('relatorios.html', por_titular=por_titular,
                           por_mes=por_mes, por_cartao=por_cartao, alertas=get_alertas())

# ─────────────────────────────────────────────
# UTILIZADORES
# ─────────────────────────────────────────────

@app.route('/utilizadores')
@login_required
def utilizadores():
    conn = get_db()
    lista = conn.execute("SELECT * FROM utilizadores ORDER BY nome").fetchall()
    conn.close()
    return render_template('utilizadores.html', utilizadores=lista, alertas=get_alertas())

@app.route('/utilizadores/novo', methods=['GET', 'POST'])
@login_required
def utilizador_novo():
    if request.method == 'POST':
        nome = request.form.get('nome', '').strip()
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        if not nome or not username or not password:
            flash('Todos os campos são obrigatórios.', 'danger')
            return render_template('utilizador_form.html', utilizador=None, alertas=get_alertas())
        conn = get_db()
        try:
            conn.execute("INSERT INTO utilizadores (nome, username, password_hash) VALUES (?,?,?)",
                         (nome, username, generate_password_hash(password)))
            conn.commit()
            flash(f'Utilizador "{nome}" criado com sucesso.', 'success')
            conn.close()
            return redirect(url_for('utilizadores'))
        except sqlite3.IntegrityError:
            flash('Já existe um utilizador com esse username.', 'danger')
        conn.close()
    return render_template('utilizador_form.html', utilizador=None, alertas=get_alertas())

@app.route('/utilizadores/<int:uid>/password', methods=['GET', 'POST'])
@login_required
def utilizador_password(uid):
    conn = get_db()
    utilizador = conn.execute("SELECT * FROM utilizadores WHERE id=?", (uid,)).fetchone()
    if not utilizador:
        conn.close()
        flash('Utilizador não encontrado.', 'danger')
        return redirect(url_for('utilizadores'))
    if request.method == 'POST':
        nova_password = request.form.get('password', '')
        if len(nova_password) < 6:
            flash('A password deve ter pelo menos 6 caracteres.', 'danger')
            return render_template('utilizador_password.html', utilizador=utilizador, alertas=get_alertas())
        conn.execute("UPDATE utilizadores SET password_hash=? WHERE id=?",
                     (generate_password_hash(nova_password), uid))
        conn.commit()
        conn.close()
        flash('Password alterada com sucesso.', 'success')
        return redirect(url_for('utilizadores'))
    conn.close()
    return render_template('utilizador_password.html', utilizador=utilizador, alertas=get_alertas())

@app.route('/utilizadores/<int:uid>/toggle', methods=['POST'])
@login_required
def utilizador_toggle(uid):
    if uid == current_user.id:
        flash('Não pode desativar a sua própria conta.', 'danger')
        return redirect(url_for('utilizadores'))
    conn = get_db()
    u = conn.execute("SELECT ativo FROM utilizadores WHERE id=?", (uid,)).fetchone()
    if u:
        novo = 0 if u['ativo'] else 1
        conn.execute("UPDATE utilizadores SET ativo=? WHERE id=?", (novo, uid))
        conn.commit()
    conn.close()
    flash('Estado do utilizador atualizado.', 'info')
    return redirect(url_for('utilizadores'))

# ─────────────────────────────────────────────
# WSGI entry point para PythonAnywhere
# ─────────────────────────────────────────────
init_db()

if __name__ == '__main__':
    app.run(debug=False)