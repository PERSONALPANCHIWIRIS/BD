#!/usr/bin/python3
# Copyright (c) BDist Development Team
# Distributed under the terms of the Modified BSD License.
import os
from logging.config import dictConfig

from flask import Flask, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from psycopg.rows import namedtuple_row
from psycopg_pool import ConnectionPool
from psycopg import errors
from math import floor
from random import random


dictConfig(
    {
        "version": 1,
        "formatters": {
            "default": {
                "format": "[%(asctime)s] %(levelname)s in %(module)s:%(lineno)s - %(funcName)20s(): %(message)s",
            }
        },
        "handlers": {
            "wsgi": {
                "class": "logging.StreamHandler",
                "stream": "ext://flask.logging.wsgi_errors_stream",
                "formatter": "default",
            }
        },
        "root": {"level": "INFO", "handlers": ["wsgi"]},
    }
)

RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")

app = Flask(__name__)
app.config.from_prefixed_env()
log = app.logger
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["200 per day", "50 per hour"],
    storage_uri=RATELIMIT_STORAGE_URI,
)

# Use the DATABASE_URL environment variable if it exists, otherwise use the default.
# Use the format postgres://username:password@hostname/database_name to connect to the database.
DATABASE_URL = os.environ.get("DATABASE_URL", "postgres://aviacao:aviacao@postgres/aviacao")

pool = ConnectionPool(
    conninfo=DATABASE_URL,
    kwargs={
        "autocommit": True,  # If True don’t start transactions automatically.
        "row_factory": namedtuple_row,
    },
    min_size=4,
    max_size=10,
    open=True,
    # check=ConnectionPool.check_connection,
    name="postgres_pool",
    timeout=5,
)


def is_decimal(s):
    """Returns True if string is a parseable float number."""
    try:
        float(s)
        return True
    except ValueError:
        return False


@app.route("/", methods=("GET",))
@limiter.limit("1 per second")
def aeroporto_index():
    """Show all the aeroportos, most recent first."""
    
    try:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                # Query já é segura pois não usa parâmetros externos
                aeroportos = cur.execute(
                    """
                    SELECT nome, cidade, codigo
                    FROM aeroporto
                    ORDER BY cidade ASC;
                    """
                ).fetchall()
                log.debug(f"Found {cur.rowcount} rows.")
                
                # Convert to list of dicts for better JSON serialization
                result = [{"nome": row.nome, "cidade": row.cidade, "codigo:": row.codigo} for row in aeroportos]
                
        return jsonify({"data": result, "status": "success"}), 200
        
    except Exception as e:
        log.error(f"Error fetching airports: {str(e)}")
        return jsonify({"message": "Error fetching airports", "status": "error"}), 500


@app.route("/voos/<partida>/", methods=("GET",))
@limiter.limit("1 per second")
def voos_partida(partida):
    """Lista todos os voos que partem do aeroporto até 12h após o momento da consulta."""
    
    # Validate airport code
    if not partida or len(partida) != 3 or not partida.isupper():
        return jsonify({"message": "Invalid airport code format", "status": "error"}), 400

    
    try:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                """
                SELECT codigo 
                FROM aeroporto 
                WHERE codigo = %(partida)s
                """,
                {"partida": partida},
                )
                aeroporto = cur.fetchone()
                
                if not aeroporto:
                    return jsonify({"message": "Airport does not exist", "status": "error"}), 400
                
                cur.execute(
                    """
                    SELECT v.no_serie, v.hora_partida, a_chegada.nome as aeroporto_chegada
                    FROM voo v
                    JOIN aeroporto a_partida ON v.partida = a_partida.codigo
                    JOIN aeroporto a_chegada ON v.chegada = a_chegada.codigo
                    WHERE v.partida = %(partida)s 
                    AND v.hora_partida >= CURRENT_TIMESTAMP
                    AND v.hora_partida <= CURRENT_TIMESTAMP + INTERVAL '12 hours'
                    ORDER BY v.hora_partida;
                    """,
                    {"partida": partida},
                )
                
                # Then fetch results
                voos = cur.fetchall()
                
                result = [{
                    "no_serie": row[0],
                    "hora_partida": row[1].isoformat(),
                    "aeroporto_chegada": row[2]
                } for row in voos]
                
        return jsonify({"data": result, "status": "success"}), 200
        
    except Exception as e:
        log.error(f"Error fetching flights from {partida}: {str(e)}")
        return jsonify({"message": "Error fetching flights", "status": "error"}), 500



@app.route("/voos/<partida>/<chegada>/", methods=("GET",))
@limiter.limit("1 per second")
def voos_rota(partida, chegada):
    """Lista os próximos três voos entre aeroportos com bilhetes disponíveis."""
    
    # Validate airport codes
    if not all(len(code) == 3 and code.isupper() for code in [partida, chegada]):
        return jsonify({"message": "Invalid airport code format", "status": "error"}), 400
    
    if partida == chegada:
        return jsonify({"message": "Departure and arrival airports must be different", "status": "error"}), 400
    
    try:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT codigo 
                    FROM aeroporto 
                    WHERE codigo = %(partida)s
                    """,
                    {"partida": partida},
                )
                aeroporto1 = cur.fetchone()
                
                if not aeroporto1:
                    return jsonify({"message": "Airport " + partida + " does not exist in database", "status": "error"}), 400

                cur.execute(
                    """
                    SELECT codigo 
                    FROM aeroporto 
                    WHERE codigo = %(chegada)s
                    """,
                    {"chegada": chegada},
                )
                aeroporto2 = cur.fetchone()
                
                if not aeroporto2:
                    return jsonify({"message": "Airport " + chegada + " does not exist in database", "status": "error"}), 400
                
                voos = cur.execute(
                    """
                    WITH voos_capacidade AS (
                        SELECT v.id, v.no_serie, v.hora_partida,
                               COUNT(CASE WHEN a.prim_classe = TRUE THEN 1 END) as assentos_1c,
                               COUNT(CASE WHEN a.prim_classe = FALSE THEN 1 END) as assentos_2c
                        FROM voo v
                        JOIN assento a ON v.no_serie = a.no_serie
                        WHERE v.partida = %(partida)s AND v.chegada = %(chegada)s 
                        AND v.hora_partida > NOW()
                        GROUP BY v.id, v.no_serie, v.hora_partida
                    ),
                    voos_vendidos AS (
                        SELECT v.id,
                               COUNT(CASE WHEN b.prim_classe = TRUE THEN 1 END) as vendidos_1c,
                               COUNT(CASE WHEN b.prim_classe = FALSE THEN 1 END) as vendidos_2c
                        FROM voo v
                        LEFT JOIN bilhete b ON v.id = b.voo_id
                        WHERE v.partida = %(partida)s AND v.chegada = %(chegada)s
                        GROUP BY v.id
                    )
                    SELECT vc.no_serie, vc.hora_partida
                    FROM voos_capacidade vc
                    JOIN voos_vendidos vv ON vc.id = vv.id
                    WHERE (vc.assentos_1c > vv.vendidos_1c) OR (vc.assentos_2c > vv.vendidos_2c)
                    ORDER BY vc.hora_partida
                    LIMIT 3;
                    """,
                    {"partida": partida, "chegada": chegada}
                ).fetchall()
                
                result = [{
                    "no_serie": row.no_serie,
                    "hora_partida": row.hora_partida.isoformat()
                } for row in voos]
                
        return jsonify({"data": result, "status": "success"}), 200
        
    except Exception as e:
        log.error(f"Error fetching flights from {partida} to {chegada}: {str(e)}")
        return jsonify({"message": "Error fetching flights" , "status": "error"}), 500


@app.route("/compra/<voo>",methods=("PUT","POST",),)
@limiter.limit("1 per second")
def compra_bilhete(voo):
    if not voo or not voo.isdigit():
        return jsonify({"message": "Invalid voo code format", "status": "error"}), 400

    data = request.get_json()

    if not data:
        return jsonify({"message": "No JSON data provided", "status": "error"}), 400
    
    nif = data.get('nif_cliente')
    bilhetes = data.get('bilhetes', [])

    if not nif or not nif.strip() or len(nif.strip()) != 9 or not nif.strip().isdigit(): 
        return jsonify({"message": "Invalid 'nif_cliente' format", "status": "error"}), 400
    
    if not bilhetes:
        return jsonify({"erro": "Lista de bilhetes vazia"}), 400
        
    # Validar formato dos bilhetes
    nomes_passageiros = []
    bilhetes_processados = []
    for bilhete in bilhetes:
        if not bilhete.get('nome_passageiro') or not bilhete.get('classe'):
            return jsonify({"message": "Dados de bilhete incompletos", "status": "error"}), 400
        
        # Aceitar tanto formato numérico quanto textual para classes
        classe = bilhete['classe']
        if classe not in ['primeira', 'segunda', '1', '2']:
            return jsonify({"message": "Classe deve ser 'primeira', 'segunda', '1' ou '2'", "status": "error"}), 400
        
        # Verificar se há nomes duplicados na mesma compra
        nome = bilhete['nome_passageiro'].strip()
        if nome in nomes_passageiros:
            return jsonify({"message": f"Passageiro '{nome}' não pode ter múltiplos bilhetes na mesma compra", "status": "error"}), 400
        nomes_passageiros.append(nome)
        bilhetes_processados.append((nome, classe))

    try: 
        with pool.connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT *
                        FROM voo
                        WHERE id = %(voo)s AND hora_partida > CURRENT_TIMESTAMP
                        """, 
                        {"voo": voo}
                    )
                    voo_info = cur.fetchone()

                    if not voo_info:
                        return jsonify({"message": "Flight does not exist or flight has already taken off", "status": "error"}), 400
                    
                    cur.execute(
                        """
                        INSERT INTO venda (nif_cliente, hora)
                        VALUES (%(nif)s, CURRENT_TIMESTAMP)
                        RETURNING codigo_reserva;
                        """,
                        {"nif": nif}
                    )
                    
                    codigo_reserva = cur.fetchone().codigo_reserva
                    
                    for (nome, classe) in bilhetes_processados:
                        if classe in ["primeira", "1"]:
                            preco = 800 + floor(random() * 1200)
                            voo_id = voo_info[0]
                            no_serie = voo_info[1]
                        
                            cur.execute(
                                """
                                INSERT INTO bilhete (voo_id, codigo_reserva, nome_passegeiro, preco, prim_classe, no_serie)
                                VALUES (%(voo_id)s, %(codigo_reserva)s, %(nome)s, %(preco)s, true, %(no_serie)s)
                                RETURNING codigo_reserva;
                                """,
                                {"voo_id": voo_id, "codigo_reserva":codigo_reserva, "nome": nome, "preco": preco , "no_serie": no_serie}
                            )

                        elif classe in ["segunda", "2"]:
                            preco = 100 + floor(random() * 400)
                            voo_id = voo_info[0]
                            no_serie = voo_info[1]
                        
                            cur.execute(
                                """
                                INSERT INTO bilhete (voo_id, codigo_reserva, nome_passegeiro, preco, prim_classe, no_serie)
                                VALUES (%(voo_id)s, %(codigo_reserva)s, %(nome)s, %(preco)s,false, %(no_serie)s)
                                RETURNING codigo_reserva;
                                """,
                                {"voo_id": voo_id, "codigo_reserva":codigo_reserva, "nome": nome, "preco": preco, "no_serie": no_serie}
                            )
        
        return  jsonify({"message": "Flight booked from " + voo_info[4] + " to " + voo_info[5] + "!", "status": "success"}), 200

    except errors.RaiseException as e:
        # algum trigger levantou exceção
        msg = str(e).split('\n')[0]
        log.warning(f"Erro de trigger: {msg}")
        return jsonify({"message": msg, "status": "error"}), 400

    except Exception as e:
        
        return jsonify({"message": "Error booking flight" , "status": "error"}), 500


@app.route("/checkin/<bilhete>",methods=("PUT","POST",),)
@limiter.limit("1 per second")
def checkin_bilhete(bilhete):
    if not bilhete: 
        return jsonify({"message": "Inexistent ticket", "status": "error"}), 400

    
    try: 
        with pool.connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT *
                        FROM bilhete
                        WHERE id = %(bilhete_id)s
                        """,
                        {"bilhete_id": bilhete}
                    )
                    bilhete_info = cur.fetchone()

                    if not bilhete_info:
                        return jsonify({"message": "Inexistent ticket id", "status": "error"}), 400

                    if bilhete_info[6]:
                        return jsonify({"message": "Ticket already checked-in", "status": "error"}), 400
                        
                    

                    cur.execute(
                        """
                        SELECT lugar
                        FROM assento 
                        WHERE no_serie = %(no_serie)s
                        AND prim_classe = %(classe)s
                        
                        EXCEPT
                        
                        SELECT lugar
                        FROM bilhete
                        WHERE voo_id = %(id)s
                        AND prim_classe = %(classe)s
                        """,
                        {"no_serie": bilhete_info[7], "classe": bilhete_info[5] ,"id": bilhete_info[1]}
                    )

                    lugar = cur.fetchone()[0]
                        

                    cur.execute(
                        """
                        UPDATE bilhete 
                        SET lugar = %(lugar)s
                        WHERE id = %(bilhete_id)s
                        """,
                        {"lugar": lugar, "bilhete_id": bilhete}
                    )
                    
                    return jsonify({"message": "Ticket with id: " + bilhete + " checked successfully!" , "status": "success"}), 200
    except errors.RaiseException as e:
        # algum trigger levantou exceção
        msg = str(e).split('\n')[0]
        log.warning(f"Erro de trigger: {msg}")
        return jsonify({"message": msg, "status": "error"}), 400
         
    except Exception as e:
        return jsonify({"message": "Error fetching flights: " + str(e), "status": "error"}), 500



if __name__ == "__main__":
    app.run()
