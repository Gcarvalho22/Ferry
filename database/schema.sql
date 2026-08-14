-- Base de dados: Ferryboat Aveiro
-- Tabela de utilizadores do sistema (funcionários da Câmara)
CREATE TABLE IF NOT EXISTS utilizadores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    ativo INTEGER DEFAULT 1,
    criado_em DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Tabela de titulares dos cartões
CREATE TABLE IF NOT EXISTS titulares (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    departamento TEXT,
    email TEXT,
    telefone TEXT,
    ativo INTEGER DEFAULT 1,
    criado_em DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Tabela de cartões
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

-- Tabela de viagens
CREATE TABLE IF NOT EXISTS viagens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cartao_id INTEGER NOT NULL,
    sentido TEXT NOT NULL CHECK(sentido IN ('Forte da Barra → S. Jacinto', 'S. Jacinto → Forte da Barra', 'Ida e Volta', 'Sem desconto')),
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

-- Tabela de carregamentos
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

-- Utilizador administrador padrão (password: admin123)
INSERT OR IGNORE INTO utilizadores (nome, username, password_hash) 
VALUES ('Administrador', 'admin', 'pbkdf2:sha256:600000$salt$hash_placeholder');