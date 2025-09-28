import random
from datetime import datetime, timedelta

Aeroportos = [
    ('LHR', 'London Heathrow Airport', 'Londres', 'Reino Unido'),
    ('LGW', 'London Gatwick Airport', 'Londres', 'Reino Unido'),
    ('CDG', 'Charles de Gaulle Airport', 'Paris', 'França'),
    ('ORY', 'Orly Airport', 'Paris', 'França'),
    ('MAD', 'Madrid-Barajas Airport', 'Madrid', 'Espanha'),
    ('BCN', 'Barcelona-El Prat Airport', 'Barcelona', 'Espanha'),
    ('FCO', 'Rome Fiumicino Airport', 'Roma', 'Itália'),
    ('MUC', 'Munich Airport', 'Munique', 'Alemanha'),
    ('AMS', 'Amsterdam Airport Schiphol', 'Amsterdão', 'Países Baixos'),
    ('ZUR', 'Zurich Airport', 'Zurique', 'Suíça'),
    ('VIE', 'Vienna International Airport', 'Viena', 'Áustria'),
    ('LIS', 'Humberto Delgado Airport', 'Lisboa', 'Portugal')
]

Aeronaves = [
    ('B737-001', 'Boeing 737-800'),
    ('B737-002', 'Boeing 737-800'),
    ('B737-003', 'Boeing 737-800'),
    ('B737-004', 'Boeing 737-800'),
    ('A320-001', 'Airbus A320'),
    ('A320-002', 'Airbus A320'),
    ('A320-003', 'Airbus A320'),
    ('A350-001', 'Airbus A350'),
    ('A350-002', 'Airbus A350'),
    ('B777-001', 'Boeing 777'),
    ('B777-002', 'Boeing 777')
]

# Parâmetros
MIN_VOOS_POR_DIA = 5
DATA_INICIO = datetime(2025, 1, 1)
DATA_FIM = datetime(2025, 7, 31)
TEMPO_MINIMO_ESPERA = timedelta(minutes=45)
TEMPO_MINIMO_VOO = timedelta(hours=1, minutes=30)
TEMPO_MAXIMO_VOO = timedelta(hours=3, minutes=30)

# Obter apenas os códigos dos aeroportos
aeroportos_cod = [a[0] for a in Aeroportos]

# Inicializar posição inicial de cada avião (distribuir pelos aeroportos)
avi_posicao = {}
for i, (plane_code, _) in enumerate(Aeronaves):
    avi_posicao[plane_code] = aeroportos_cod[i % len(aeroportos_cod)]

plane_codes = [a[0] for a in Aeronaves]

# print("Posição inicial dos aviões:")
# for no_serie, posicao in avi_posicao.items():
#     print(f"{no_serie}: {posicao}")

# Função para gerar hora de partida e chegada
def gerar_horas(ultima_chegada):
    partida = ultima_chegada + TEMPO_MINIMO_ESPERA
    duracao = TEMPO_MINIMO_VOO + timedelta(minutes=random.randint(0, int((TEMPO_MAXIMO_VOO - TEMPO_MINIMO_VOO).total_seconds() // 60)))
    chegada = partida + duracao
    return partida, chegada

def get_plane_at_airport(avi_posicao, aeroporto):
    for plane_code, posicao in avi_posicao.items():
        if posicao == aeroporto:
            return plane_code
    return None

# Gerar voos
voos = []
ja_feitos = set()  # Para evitar voos repetidos
ultimas_data = {}
id = 1
dias = (DATA_FIM - DATA_INICIO).days + 1
for dia in range(dias):
    data_base = DATA_INICIO + timedelta(days=dia)
    voos_dia = []
    #usados_hoje = set()
    # Garantir pelo menos MIN_VOOS_POR_DIA
    #while len(voos_dia) < MIN_VOOS_POR_DIA:
    for i in range(random.randint(6, 10)):
        #for no_serie, _ in Aeronaves:
        plane_code = random.choice(plane_codes)
        partida_atual = avi_posicao[plane_code]
        # Escolher destino diferente
        destinos_possiveis = [a for a in aeroportos_cod if a != partida_atual]
        if not destinos_possiveis:
            continue     
        chegada = random.choice(destinos_possiveis)
        ultima_chegada = ultimas_data.get(plane_code)
        if ultima_chegada is None or ultima_chegada.date() < data_base.date():
            hora_partida = datetime.combine(data_base, datetime.min.time()) + timedelta(hours=random.randint(6, 18))
        else:
            hora_partida = ultima_chegada + TEMPO_MINIMO_ESPERA
        #Já escolhimos partida e chegadac
        #hora_partida = datetime.combine(data_base, datetime.min.time()) + timedelta(hours=random.randint(6, 18))


        duracao = TEMPO_MINIMO_VOO + timedelta(minutes=random.randint(0, int((TEMPO_MAXIMO_VOO - TEMPO_MINIMO_VOO).total_seconds() // 60)))
        hora_chegada = hora_partida + duracao
        voo = (id, plane_code, hora_partida.strftime("%Y-%m-%d %H:%M"), hora_chegada.strftime("%Y-%m-%d %H:%M"), partida_atual, chegada)
        if (hora_partida, partida_atual, chegada) in ja_feitos:
            continue

        ja_feitos.add((hora_partida, partida_atual, chegada))
        voos_dia.append(voo)
        id = id + 1
            #usados_hoje.add((partida_atual, chegada))
        avi_posicao[plane_code] = chegada
        ultimas_data[plane_code] = hora_chegada
        #print("PRIMEIRO:", partida_atual, chegada)

        # Voo de retorno obrigatório
        return_plane_code = get_plane_at_airport(avi_posicao, chegada)
        if return_plane_code is None:
            return_plane_code = plane_code  # Se não houver avião no aeroporto de chegada, usar o mesmo avião

        ultima_chegada_ret = ultimas_data.get(return_plane_code)
        if ultima_chegada_ret is None or ultima_chegada_ret.date() < data_base.date():
            hora_partida_ret = hora_chegada + TEMPO_MINIMO_ESPERA
        else:
            hora_partida_ret = ultima_chegada_ret + TEMPO_MINIMO_ESPERA


        #hora_partida_ret = hora_chegada + TEMPO_MINIMO_ESPERA
        duracao_ret = TEMPO_MINIMO_VOO + timedelta(minutes=random.randint(0, int((TEMPO_MAXIMO_VOO - TEMPO_MINIMO_VOO).total_seconds() // 60)))
        hora_chegada_ret = hora_partida_ret + duracao_ret

        voo_ret = (id, return_plane_code, hora_partida_ret.strftime("%Y-%m-%d %H:%M"), hora_chegada_ret.strftime("%Y-%m-%d %H:%M"), chegada, partida_atual)
        if (hora_partida_ret, chegada, partida_atual) in ja_feitos:
            continue

        ja_feitos.add((hora_partida_ret, chegada, partida_atual))
        voos_dia.append(voo_ret)
        id = id + 1
        #print("DEPOIS:", partida_atual, chegada)

        avi_posicao[return_plane_code] = partida_atual  # Para garantir que o próximo voo parte do último aeroporto de chegada
        ultimas_data[return_plane_code] = hora_chegada_ret

            # if len(voos_dia) >= MIN_VOOS_POR_DIA:
            #     break
    voos.extend(voos_dia[:MIN_VOOS_POR_DIA])

    for voo in voos_dia:
        print(f"{voo},")

# Exemplo de impressão
#for voo in voos:
    #print(voo)