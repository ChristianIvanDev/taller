CREATE TABLE candado (id INT PRIMARY KEY) ENGINE=InnoDB;

CREATE TABLE personas (
  nombre VARCHAR(40) PRIMARY KEY,
  huella CHAR(64) NOT NULL UNIQUE
) ENGINE=InnoDB;

CREATE TABLE piezas (
  id INT AUTO_INCREMENT PRIMARY KEY,
  clave VARCHAR(40) NOT NULL UNIQUE,
  nombre VARCHAR(120) NOT NULL,
  precio BIGINT NOT NULL CHECK (precio >= 0),
  existencia INT NOT NULL DEFAULT 0,
  apartadas INT NOT NULL DEFAULT 0,
  CONSTRAINT no_se_promete_dos_veces CHECK (apartadas >= 0 AND apartadas <= existencia)
) ENGINE=InnoDB;

CREATE TABLE ordenes (
  id INT AUTO_INCREMENT PRIMARY KEY,
  cliente VARCHAR(80) NOT NULL,
  equipo VARCHAR(120) NOT NULL,
  falla VARCHAR(500) NOT NULL,
  estado VARCHAR(20) NOT NULL,
  propuesta INT NULL,
  autorizada INT NULL,
  espera_desde BIGINT NULL,
  huella CHAR(64) NOT NULL UNIQUE,
  creada BIGINT NOT NULL,
  CHECK (estado IN ('recibida', 'esperando', 'por reparar', 'en reparación', 'terminada', 'entregada', 'cancelada'))
) ENGINE=InnoDB;

CREATE TABLE presupuestos (
  orden_id INT NOT NULL,
  version INT NOT NULL,
  total BIGINT NOT NULL,
  respuesta VARCHAR(12) NULL,
  PRIMARY KEY (orden_id, version),
  FOREIGN KEY (orden_id) REFERENCES ordenes (id)
) ENGINE=InnoDB;

CREATE TABLE renglones (
  id INT AUTO_INCREMENT PRIMARY KEY,
  orden_id INT NOT NULL,
  version INT NOT NULL,
  pieza_id INT NULL,
  descripcion VARCHAR(120) NOT NULL,
  cantidad INT NOT NULL CHECK (cantidad > 0),
  precio BIGINT NOT NULL CHECK (precio >= 0),
  FOREIGN KEY (orden_id, version) REFERENCES presupuestos (orden_id, version),
  FOREIGN KEY (pieza_id) REFERENCES piezas (id)
) ENGINE=InnoDB;

CREATE TABLE apartados (
  orden_id INT NOT NULL,
  pieza_id INT NOT NULL,
  cantidad INT NOT NULL CHECK (cantidad > 0),
  PRIMARY KEY (orden_id, pieza_id),
  FOREIGN KEY (orden_id) REFERENCES ordenes (id),
  FOREIGN KEY (pieza_id) REFERENCES piezas (id)
) ENGINE=InnoDB;

CREATE TABLE recepciones (
  remision VARCHAR(40) NOT NULL,
  pieza_id INT NOT NULL,
  cantidad INT NOT NULL CHECK (cantidad > 0),
  PRIMARY KEY (remision, pieza_id),
  FOREIGN KEY (pieza_id) REFERENCES piezas (id)
) ENGINE=InnoDB;

CREATE TABLE bitacora (
  id INT AUTO_INCREMENT PRIMARY KEY,
  cuando BIGINT NOT NULL,
  quien VARCHAR(40) NOT NULL,
  que VARCHAR(20) NOT NULL,
  orden_id INT NULL,
  pieza_id INT NULL,
  cantidad INT NULL,
  version INT NULL,
  FOREIGN KEY (orden_id) REFERENCES ordenes (id),
  FOREIGN KEY (pieza_id) REFERENCES piezas (id)
) ENGINE=InnoDB;

CREATE TRIGGER bitacora_no_cambia BEFORE UPDATE ON bitacora FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'la bitacora no se cambia';
CREATE TRIGGER bitacora_no_se_borra BEFORE DELETE ON bitacora FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'la bitacora no se borra';
CREATE TRIGGER presupuesto_no_cambia BEFORE UPDATE ON renglones FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'un presupuesto enviado no se cambia';

CREATE INDEX quien_sigue ON ordenes (estado, espera_desde, id);

INSERT INTO candado VALUES (1);
