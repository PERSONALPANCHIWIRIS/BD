-- Script para gerar vendas e bilhetes para a base de dados Aviacao
-- Requisitos: >= 30.000 bilhetes, >= 10.000 vendas
-- Todos os voos devem ter bilhetes de 1ª e 2ª classe
-- Bilhetes de voos realizados devem ter check-in feito

-- Função para gerar NIFs aleatórios válidos
CREATE OR REPLACE FUNCTION generate_random_nif() RETURNS CHAR(9) AS $$
DECLARE
    nif CHAR(9);
    digits INTEGER[];
    checksum INTEGER;
    i INTEGER;
BEGIN
    -- Gerar 8 dígitos aleatórios
    FOR i IN 1..8 LOOP
        digits[i] := floor(random() * 10)::INTEGER;
    END LOOP;
    
    -- Calcular dígito de controlo
    checksum := 0;
    FOR i IN 1..8 LOOP
        checksum := checksum + digits[i] * (10 - i);
    END LOOP;
    
    checksum := checksum % 11;
    IF checksum < 2 THEN
        digits[9] := checksum;
    ELSE
        digits[9] := 11 - checksum;
    END IF;
    
    -- Construir NIF
    nif := '';
    FOR i IN 1..9 LOOP
        nif := nif || digits[i]::TEXT;
    END LOOP;
    
    RETURN nif;
END;
$$ LANGUAGE plpgsql;

-- Função para gerar nomes de passageiros aleatórios únicos
CREATE OR REPLACE FUNCTION generate_unique_name(voo_id_param INTEGER, reserva_param INTEGER) RETURNS VARCHAR(80) AS $$
DECLARE
    first_names TEXT[] := ARRAY['Ana', 'João', 'Maria', 'Pedro', 'Catarina', 'Miguel', 'Sofia', 'Tiago', 'Inês', 'Gonçalo',
                               'Beatriz', 'Francisco', 'Mariana', 'António', 'Carolina', 'Diogo', 'Leonor', 'Tomás', 'Marta', 'Rafael',
                               'Constança', 'Rodrigo', 'Alice', 'Salvador', 'Matilde', 'Afonso', 'Francisca', 'Lourenço', 'Teresa', 'Martim',
                               'James', 'Emma', 'Oliver', 'Charlotte', 'William', 'Sophia', 'Henry', 'Amelia', 'Alexander', 'Isabella',
                               'Michael', 'Mia', 'Benjamin', 'Evelyn', 'Jacob', 'Harper', 'Daniel', 'Camila', 'Matthew', 'Gianna',
                               'Lucas', 'Abigail', 'Mason', 'Luna', 'Ethan', 'Ella', 'Logan', 'Elizabeth', 'Sebastian', 'Emily'];
    
    last_names TEXT[] := ARRAY['Silva', 'Santos', 'Ferreira', 'Pereira', 'Oliveira', 'Costa', 'Rodrigues', 'Martins', 'Jesus', 'Sousa',
                              'Fernandes', 'Gonçalves', 'Gomes', 'Lopes', 'Marques', 'Alves', 'Almeida', 'Ribeiro', 'Pinto', 'Carvalho',
                              'Teixeira', 'Moreira', 'Correia', 'Mendes', 'Nunes', 'Soares', 'Vieira', 'Monteiro', 'Cardoso', 'Rocha',
                              'Smith', 'Johnson', 'Brown', 'Davis', 'Miller', 'Wilson', 'Moore', 'Taylor', 'Anderson', 'Thomas',
                              'Jackson', 'White', 'Harris', 'Martin', 'Thompson', 'Garcia', 'Martinez', 'Robinson', 'Clark', 'Rodriguez',
                              'Lewis', 'Lee', 'Walker', 'Hall', 'Allen', 'Young', 'Hernandez', 'King', 'Wright', 'Lopez'];
    
    nome_completo VARCHAR(80);
    counter INTEGER := 0;
BEGIN
    LOOP
        nome_completo := first_names[1 + floor(random() * array_length(first_names, 1))] || ' ' || 
                        last_names[1 + floor(random() * array_length(last_names, 1))];
        
        -- Verificar se o nome já existe para esta combinação voo/reserva
        IF NOT EXISTS (
            SELECT 1 FROM bilhete 
            WHERE voo_id = voo_id_param 
              AND codigo_reserva = reserva_param 
              AND nome_passegeiro = nome_completo
        ) THEN
            EXIT;
        END IF;
        
        counter := counter + 1;
        IF counter > 50 THEN
            -- Se não conseguir um nome único, adicionar um sufixo
            nome_completo := nome_completo || ' ' || counter::TEXT;
            EXIT;
        END IF;
    END LOOP;
    
    RETURN nome_completo;
END;
$$ LANGUAGE plpgsql;

-- Limpar dados existentes de vendas e bilhetes
DELETE FROM bilhete;
DELETE FROM venda;

-- Reset das sequências
ALTER SEQUENCE venda_codigo_reserva_seq RESTART WITH 1;
ALTER SEQUENCE bilhete_id_seq RESTART WITH 1;

-- Script principal de geração
DO $$
DECLARE
    total_vendas INTEGER := 0;
    total_bilhetes INTEGER := 0;
    target_vendas INTEGER := 15000; -- Objetivo: >= 10.000 vendas
    target_bilhetes INTEGER := 80000; -- Objetivo: >= 30.000 bilhetes
    
    voo_record RECORD;
    aeroporto_codes TEXT[];
    current_date_time TIMESTAMP := '2025-06-17 23:59:59'::TIMESTAMP; -- Definido para 17 de junho
    
    -- Variáveis para cada venda
    num_bilhetes INTEGER;
    nif_cliente CHAR(9);
    balcao_venda CHAR(3);
    hora_venda TIMESTAMP;
    classe_bilhete BOOLEAN;
    preco_base NUMERIC(7,2);
    preco_bilhete NUMERIC(7,2);
    nome_passageiro VARCHAR(80);
    codigo_reserva_atual INTEGER;
    
    -- Controlo de capacidade por voo
    assentos_1c INTEGER;
    assentos_2c INTEGER;
    vendidos_1c INTEGER;
    vendidos_2c INTEGER;
    
BEGIN
    -- Obter códigos dos aeroportos para usar como balcões
    SELECT ARRAY_AGG(codigo) INTO aeroporto_codes FROM aeroporto;
    
    RAISE NOTICE 'Iniciando geração de vendas e bilhetes...';
    RAISE NOTICE 'Data de referência para check-ins: %', current_date_time;
    RAISE NOTICE 'Meta: % vendas, % bilhetes', target_vendas, target_bilhetes;
    
    -- Loop através de todos os voos para garantir que todos têm bilhetes de ambas as classes
    FOR voo_record IN 
        SELECT v.id, v.no_serie, v.hora_partida, v.hora_chegada, v.partida, v.chegada
        FROM voo v
        ORDER BY v.hora_partida
    LOOP
        -- Calcular capacidade do avião para este voo
        SELECT 
            COUNT(*) FILTER (WHERE prim_classe = true),
            COUNT(*) FILTER (WHERE prim_classe = false)
        INTO assentos_1c, assentos_2c
        FROM assento 
        WHERE no_serie = voo_record.no_serie;
        
        vendidos_1c := 0;
        vendidos_2c := 0;
        
        -- Determinar quantas vendas fazer para este voo (entre 3 e 8 vendas por voo)
        FOR i IN 1..(3 + floor(random() * 6)) LOOP
            IF total_vendas >= target_vendas AND total_bilhetes >= target_bilhetes THEN
                EXIT;
            END IF;
            
            -- Gerar dados da venda
            nif_cliente := generate_random_nif();
            balcao_venda := aeroporto_codes[1 + floor(random() * array_length(aeroporto_codes, 1))];
            
            -- Hora da venda deve ser anterior à partida (entre 1 e 90 dias antes)
            hora_venda := voo_record.hora_partida - (INTERVAL '1 day' * (1 + floor(random() * 90)));
            
            -- Inserir venda
            INSERT INTO venda (nif_cliente, balcao, hora)
            VALUES (nif_cliente, balcao_venda, hora_venda)
            RETURNING codigo_reserva INTO codigo_reserva_atual;
            
            total_vendas := total_vendas + 1;
            
            -- Determinar quantos bilhetes nesta venda (2 a 5 bilhetes por venda)
            num_bilhetes := 2 + floor(random() * 5);
            
            -- Gerar bilhetes para esta venda
            FOR j IN 1..num_bilhetes LOOP
                IF total_bilhetes >= target_bilhetes THEN
                    EXIT;
                END IF;
                
                -- Determinar classe do bilhete
                -- Garantir que cada voo tem pelo menos 1 bilhete de cada classe
                IF (vendidos_1c = 0 AND vendidos_2c > 0) OR 
                   (vendidos_1c < assentos_1c AND vendidos_2c > 0 AND random() < 0.1) THEN
                    classe_bilhete := true; -- Primeira classe
                    preco_base := 800 + floor(random() * 1200); -- 800-2000€
                    IF vendidos_1c >= assentos_1c THEN
                        CONTINUE; -- Classe lotada
                    END IF;
                    vendidos_1c := vendidos_1c + 1;
                ELSE
                    classe_bilhete := false; -- Segunda classe
                    preco_base := 100 + floor(random() * 400); -- 100-500€
                    IF vendidos_2c >= assentos_2c THEN
                        CONTINUE; -- Classe lotada
                    END IF;
                    vendidos_2c := vendidos_2c + 1;
                END IF;
                
                -- Variação de preço baseada na antecedência da compra
                preco_bilhete := preco_base * (0.7 + random() * 0.6); -- Variação de 70% a 130%
                
                nome_passageiro := generate_unique_name(voo_record.id, codigo_reserva_atual);
                
                -- Inserir bilhete
                INSERT INTO bilhete (voo_id, codigo_reserva, nome_passegeiro, preco, prim_classe, no_serie)
                VALUES (voo_record.id, codigo_reserva_atual, nome_passageiro, preco_bilhete, classe_bilhete, voo_record.no_serie);
                
                total_bilhetes := total_bilhetes + 1;
                
                -- Se o voo já aconteceu até 17 de junho (inclusive), fazer check-in
                IF voo_record.hora_chegada <= current_date_time THEN
                    -- Atribuir assento automaticamente
                    DECLARE
                        assento_livre RECORD;
                    BEGIN
                        SELECT lugar, no_serie INTO assento_livre
                        FROM assento a
                        WHERE a.no_serie = voo_record.no_serie 
                          AND a.prim_classe = classe_bilhete
                          AND NOT EXISTS (
                              SELECT 1 FROM bilhete b2 
                              WHERE b2.lugar = a.lugar 
                                AND b2.no_serie = a.no_serie 
                                AND b2.voo_id = voo_record.id
                          )
                        ORDER BY a.lugar
                        LIMIT 1;
                        
                        IF FOUND THEN
                            UPDATE bilhete 
                            SET lugar = assento_livre.lugar, no_serie = assento_livre.no_serie
                            WHERE id = currval('bilhete_id_seq');
                        END IF;
                    END;
                END IF;
            END LOOP;
        END LOOP;
        
        -- Log do progresso a cada 200 voos
        IF voo_record.id % 200 = 0 THEN
            RAISE NOTICE 'Processados % voos. Vendas: %, Bilhetes: %', voo_record.id, total_vendas, total_bilhetes;
        END IF;
    END LOOP;
    
    -- Gerar vendas adicionais se necessário para atingir os objetivos
    WHILE total_vendas < target_vendas OR total_bilhetes < target_bilhetes LOOP
        -- Selecionar um voo aleatório futuro que ainda tenha capacidade
        SELECT v.id, v.no_serie, v.hora_partida, v.hora_chegada, v.partida
        INTO voo_record
        FROM voo v
        WHERE v.hora_partida > current_date_time
          AND EXISTS (
            SELECT 1 FROM assento a 
            WHERE a.no_serie = v.no_serie 
              AND NOT EXISTS (
                  SELECT 1 FROM bilhete b 
                  WHERE b.voo_id = v.id 
                    AND b.lugar = a.lugar 
                    AND b.no_serie = a.no_serie
              )
        )
        ORDER BY random()
        LIMIT 1;
        
        IF NOT FOUND THEN
            -- Se não há voos futuros, tentar voos passados
            SELECT v.id, v.no_serie, v.hora_partida, v.hora_chegada, v.partida
            INTO voo_record
            FROM voo v
            WHERE EXISTS (
                SELECT 1 FROM assento a 
                WHERE a.no_serie = v.no_serie 
                  AND NOT EXISTS (
                      SELECT 1 FROM bilhete b 
                      WHERE b.voo_id = v.id 
                        AND b.lugar IS NOT NULL
                        AND b.lugar = a.lugar 
                        AND b.no_serie = a.no_serie
                  )
            )
            ORDER BY random()
            LIMIT 1;
        END IF;
        
        IF NOT FOUND THEN
            EXIT; -- Não há mais voos com capacidade
        END IF;
        
        -- Criar uma venda adicional
        nif_cliente := generate_random_nif();
        balcao_venda := aeroporto_codes[1 + floor(random() * array_length(aeroporto_codes, 1))];
        hora_venda := voo_record.hora_partida - (INTERVAL '1 day' * (1 + floor(random() * 90)));
        
        INSERT INTO venda (nif_cliente, balcao, hora)
        VALUES (nif_cliente, balcao_venda, hora_venda)
        RETURNING codigo_reserva INTO codigo_reserva_atual;
        
        total_vendas := total_vendas + 1;
        
        -- Adicionar 1-2 bilhetes
        FOR k IN 1..(1 + floor(random() * 2)) LOOP
            IF total_bilhetes >= target_bilhetes THEN
                EXIT;
            END IF;
            
            classe_bilhete := random() < 0.2; -- 20% primeira classe
            preco_base := CASE WHEN classe_bilhete THEN 800 + floor(random() * 1200) 
                              ELSE 100 + floor(random() * 400) END;
            preco_bilhete := preco_base * (0.7 + random() * 0.6);
            nome_passageiro := generate_unique_name(voo_record.id, codigo_reserva_atual);
            
            INSERT INTO bilhete (voo_id, codigo_reserva, nome_passegeiro, preco, prim_classe, no_serie)
            VALUES (voo_record.id, codigo_reserva_atual, nome_passageiro, preco_bilhete, classe_bilhete, voo_record.no_serie);
            
            total_bilhetes := total_bilhetes + 1;
            
            -- Check-in se voo já aconteceu até 17 de junho (inclusive)
            IF voo_record.hora_chegada <= current_date_time THEN
                DECLARE
                    assento_livre RECORD;
                BEGIN
                    SELECT lugar, no_serie INTO assento_livre
                    FROM assento a
                    WHERE a.no_serie = voo_record.no_serie 
                      AND a.prim_classe = classe_bilhete
                      AND NOT EXISTS (
                          SELECT 1 FROM bilhete b2 
                          WHERE b2.lugar = a.lugar 
                            AND b2.no_serie = a.no_serie 
                            AND b2.voo_id = voo_record.id
                      )
                    ORDER BY a.lugar
                    LIMIT 1;
                    
                    IF FOUND THEN
                        UPDATE bilhete 
                        SET lugar = assento_livre.lugar, no_serie = assento_livre.no_serie
                        WHERE id = currval('bilhete_id_seq');
                    END IF;
                END;
            END IF;
        END LOOP;
        
        -- Log do progresso das vendas extras
        IF total_vendas % 1000 = 0 THEN
            RAISE NOTICE 'Vendas extras: %, Bilhetes: %', total_vendas, total_bilhetes;
        END IF;
    END LOOP;
    
    RAISE NOTICE 'Geração concluída!';
    RAISE NOTICE 'Total de vendas criadas: %', total_vendas;
    RAISE NOTICE 'Total de bilhetes criados: %', total_bilhetes;
    
END $$;

-- Limpar funções temporárias
DROP FUNCTION IF EXISTS generate_random_nif();
DROP FUNCTION IF EXISTS generate_unique_name(INTEGER, INTEGER);

-- Verificar resultados
SELECT 
    'Vendas' as tabela,
    COUNT(*) as total
FROM venda
UNION ALL
SELECT 
    'Bilhetes' as tabela,
    COUNT(*) as total
FROM bilhete
UNION ALL
SELECT 
    'Bilhetes com check-in' as tabela,
    COUNT(*) as total
FROM bilhete 
WHERE lugar IS NOT NULL
UNION ALL
SELECT 
    'Voos com bilhetes 1ª classe' as tabela,
    COUNT(DISTINCT voo_id) as total
FROM bilhete 
WHERE prim_classe = true
UNION ALL
SELECT 
    'Voos com bilhetes 2ª classe' as tabela,
    COUNT(DISTINCT voo_id) as total
FROM bilhete 
WHERE prim_classe = false;

-- Verificar se todos os voos têm bilhetes de ambas as classes
SELECT 
    COUNT(*) as voos_sem_primeira_classe
FROM voo v
WHERE NOT EXISTS (
    SELECT 1 FROM bilhete b 
    WHERE b.voo_id = v.id AND b.prim_classe = true
);

SELECT 
    COUNT(*) as voos_sem_segunda_classe
FROM voo v
WHERE NOT EXISTS (
    SELECT 1 FROM bilhete b 
    WHERE b.voo_id = v.id AND b.prim_classe = false
);

-- Estatísticas adicionais
SELECT 
    'Receita total 1ª classe' as metrica,
    ROUND(SUM(preco), 2) as valor
FROM bilhete 
WHERE prim_classe = true
UNION ALL
SELECT 
    'Receita total 2ª classe' as metrica,
    ROUND(SUM(preco), 2) as valor
FROM bilhete 
WHERE prim_classe = false
UNION ALL
SELECT 
    'Preço médio 1ª classe' as metrica,
    ROUND(AVG(preco), 2) as valor
FROM bilhete 
WHERE prim_classe = true
UNION ALL
SELECT 
    'Preço médio 2ª classe' as metrica,
    ROUND(AVG(preco), 2) as valor
FROM bilhete 
WHERE prim_classe = false;

ANALYZE venda;
ANALYZE bilhete;