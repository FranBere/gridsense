# =============================================================================
#  GridSense · Monitor y control de consumo de un aire acondicionado
#  main.py · Firmware del ESP32 (MicroPython 1.29)
# -----------------------------------------------------------------------------
#  Proyecto  : Técnicas Digitales 4 · DIIT · Universidad Nacional de La Matanza
#  Autores   : Lucas Fuentes · Franco Berecoechea
#  Docente   : Prof. Alejandro Fourcade
#  Hardware  : ESP32 DOIT DevKit V1 · PZEM-004T 100A V4.0 · SSR-60DA
#  Versión   : 1.0 · Noviembre de 2026
# -----------------------------------------------------------------------------
#  Funciones : lee el PZEM-004T por Modbus RTU una vez por segundo, comanda el
#              SSR con protección anticiclado, aprende la línea base del
#              consumo, detecta desvíos (puntaje Z) con apagado preventivo
#              opcional y publica cada lectura por MQTT.
#  Requiere  : config.py en la placa y la librería umqtt.simple.
# =============================================================================
import time, json, network, machine, ubinascii, os
from machine import Pin, UART
import config as C

try:
    from umqtt.simple import MQTTClient
except ImportError:
    MQTTClient = None
    print("ERROR: falta umqtt.simple")

def cfg(nombre, defecto):
    return getattr(C, nombre, defecto)

ANTI_CICLO_S = cfg("ANTI_CICLO_S", 180)
UMBRAL_COMP_W = cfg("UMBRAL_COMP_W", 300)
UMBRAL_CARGA_W = cfg("UMBRAL_CARGA_W", 20)
ESTABLE_S = cfg("ESTABLE_S", 5)
ARCHIVO_BASE = "linea_base.json"

print("GridSense - Fase 4")

# ---------------- Salidas ----------------
rele = Pin(C.PIN_RELE, Pin.OUT, value=0)                          # SSR (GPIO26)
led_verde = Pin(C.PIN_LED_VERDE, Pin.OUT, value=0)                # red / MQTT (GPIO25)
led_alerta = Pin(C.PIN_LED_ALERTA, Pin.OUT, value=0)              # fuera de rango (GPIO33)
led_carga = Pin(cfg("PIN_LED_CARGA", 32), Pin.OUT, value=0)       # carga activa (GPIO32)

# ---------------- PZEM-004T (UART2, 9600 baudios) ----------------
pzem_uart = UART(2, baudrate=9600, bits=8, parity=None, stop=1,
                 tx=cfg("PIN_PZEM_TX", 17), rx=cfg("PIN_PZEM_RX", 16), timeout=200)
CMD_LEER_PZEM = bytes([0x01, 0x04, 0x00, 0x00, 0x00, 0x0A, 0x70, 0x0D])
pzem_ult = None                    # última lectura completa del PZEM (v, i, e, f, fp)

def _crc16_modbus(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 0x0001:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc

def leer_potencia_pzem():
    """Lee la potencia activa (W) del PZEM-004T. Misma lectura probada por el compañero."""
    global pzem_ult
    while pzem_uart.any():
        pzem_uart.read()
    pzem_uart.write(CMD_LEER_PZEM)
    time.sleep_ms(120)
    resp = pzem_uart.read()
    if not resp or len(resp) < 25:
        return None
    if resp[0] != 0x01 or resp[1] != 0x04 or resp[2] != 20:
        return None
    crc_recibido = resp[-2] | (resp[-1] << 8)
    if _crc16_modbus(resp[:-2]) != crc_recibido:
        return None
    # Fase 2: los otros registros de la misma respuesta
    reg = [(resp[3 + 2 * k] << 8) | resp[4 + 2 * k] for k in range(10)]
    pzem_ult = {
        "v": reg[0] / 10.0,
        "i": ((reg[2] << 16) | reg[1]) / 1000.0,
        "e": ((reg[6] << 16) | reg[5]) / 1000.0,
        "f": reg[7] / 10.0,
        "fp": reg[8] / 100.0
    }
    low_word = (resp[9] << 8) | resp[10]
    high_word = (resp[11] << 8) | resp[12]
    return ((high_word << 16) | low_word) / 10.0

# ---------------- Estado ----------------
rele_on = False
fuente_lectura = "pzem"            # "pzem" o "sim"
potencia_objetivo = cfg("POT_SIMULADA_W", 900.0)
energia_kwh = 0.0
t_lectura = time.ticks_ms()

# Anticiclado: el primer encendido tras arrancar es inmediato
t_apagado = time.ticks_add(time.ticks_ms(), -ANTI_CICLO_S * 1000)
pedido_on = False

# Línea base y anomalías
base_p = None                      # [media, desvío]
origen_base = ""                   # "local", "node-red" o ""
muestras = []
limite_muestras = cfg("MUESTRAS_BASE", 20)
t_comp = None                      # momento en que el compresor entró en marcha
seguidas = 0
en_alerta = False
msg_alerta = "Normal"
auto_apagar = True
limite_apagado = 10
nodered_descartada = None          # línea base de Node-RED ignorada tras "Recalibrar"

# ---------------- Línea base guardada ----------------
def guardar_base():
    try:
        with open(ARCHIVO_BASE, "w") as f:
            json.dump({"p": base_p, "origen": origen_base}, f)
    except OSError:
        print("No se pudo guardar la línea base")

def borrar_base():
    global base_p, origen_base, muestras, seguidas, en_alerta
    base_p = None
    origen_base = ""
    muestras = []
    seguidas = 0
    en_alerta = False
    try:
        os.remove(ARCHIVO_BASE)
    except OSError:
        pass

try:
    with open(ARCHIVO_BASE) as f:
        _b = json.load(f)
    base_p = [float(_b["p"][0]), float(_b["p"][1])]
    origen_base = _b.get("origen", "local")
    print("Línea base cargada:", base_p, "(", origen_base, ")")
except (OSError, ValueError, KeyError, TypeError, IndexError):
    print("Sin línea base guardada: se aprende con el compresor estable")

# ---------------- Red ----------------
wlan = network.WLAN(network.STA_IF)
wlan.active(True)
try:
    wlan.config(pm=wlan.PM_NONE)   # sin ahorro de energía WiFi
except Exception:
    pass

def conectar_wifi():
    if wlan.isconnected():
        return True
    print("WiFi: conectando a", C.WIFI_SSID, "...")
    try:
        wlan.disconnect()
    except OSError:
        pass
    time.sleep_ms(200)
    try:
        wlan.connect(C.WIFI_SSID, C.WIFI_PASS)
    except OSError as e:
        print("WiFi: error al conectar:", e)
        return False
    for _ in range(20):
        if wlan.isconnected():
            print("WiFi OK:", wlan.ifconfig()[0])
            return True
        time.sleep_ms(500)
    print("WiFi: sin conexión. Estado:", wlan.status())
    return False

def publicar(cliente, sub, datos):
    if cliente:
        try:
            cliente.publish((C.TOPIC + "/" + sub).encode(), json.dumps(datos))
        except OSError:
            pass

cliente = None

# ---------------- Relé con anticiclado ----------------
def segundos_espera():
    resto = ANTI_CICLO_S * 1000 - time.ticks_diff(time.ticks_ms(), t_apagado)
    return 0 if resto <= 0 else (resto + 999) // 1000

def encender():
    global rele_on, pedido_on, msg_alerta
    if rele_on:
        pedido_on = False
        return
    espera = segundos_espera()
    if espera > 0:
        if not pedido_on:
            print("Anticiclado: enciende en", espera, "s")
        pedido_on = True
        return
    rele.value(1)
    rele_on = True
    pedido_on = False
    msg_alerta = "Normal"
    print(">>> AIRE ENCENDIDO")

def apagar():
    global rele_on, pedido_on, t_apagado
    if rele_on:
        t_apagado = time.ticks_ms()
        print(">>> AIRE APAGADO")
    rele.value(0)
    rele_on = False
    pedido_on = False

# ---------------- Mensajes MQTT recibidos ----------------
def al_recibir(topic, msg):
    global potencia_objetivo, fuente_lectura, limite_muestras, auto_apagar, limite_apagado
    global base_p, origen_base, nodered_descartada, ANTI_CICLO_S, UMBRAL_COMP_W
    topic = topic.decode()
    payload = msg.strip()
    try:
        if topic.endswith("/rele"):
            if payload.upper() == b"ON":
                encender()
            elif payload.upper() == b"OFF":
                apagar()
        elif topic.endswith("/sim_potencia"):
            potencia_objetivo = float(payload)
        elif topic.endswith("/fuente"):
            f = payload.decode()
            if f in ("sim", "pzem"):
                fuente_lectura = f
                print("Fuente:", f)
        elif topic.endswith("/config_tarifa"):
            C.TARIFA = float(payload)
        elif topic.endswith("/config_muestras"):
            limite_muestras = max(5, int(payload))
        elif topic.endswith("/config_auto_apagado"):
            auto_apagar = payload.decode().upper() in ("ON", "1", "TRUE")
            print("Auto-apagado:", auto_apagar)
        elif topic.endswith("/config_limite_apagado"):
            limite_apagado = max(3, int(payload))
        elif topic.endswith("/config_anticiclo"):
            ANTI_CICLO_S = max(0, min(600, int(payload)))      # Fase 5: 0 a 600 s
            print("Anticiclado:", ANTI_CICLO_S, "s")
        elif topic.endswith("/config_umbral_comp"):
            UMBRAL_COMP_W = max(0, min(5000, int(float(payload))))   # Fase 5: W
            print("Umbral del compresor:", UMBRAL_COMP_W, "W")
        elif topic.endswith("/recalibrar"):
            nodered_descartada = None if origen_base != "node-red" else json.dumps(base_p)
            borrar_base()
            print("Recalibrar: línea base borrada, se vuelve a aprender")
            publicar(cliente, "alerta", {"msg": "Línea base borrada: aprendiendo de nuevo"})
        elif topic.endswith("/linea_base"):
            nb = json.loads(payload)
            p = nb.get("p")
            if not p or len(p) != 2 or float(p[1]) <= 0:
                print("Línea base de Node-RED inválida")
                return
            nueva = [float(p[0]), float(p[1])]
            if json.dumps(nueva) == nodered_descartada:
                return                 # misma línea base que se descartó con "Recalibrar"
            base_p = nueva
            origen_base = "node-red"
            guardar_base()
            print("Línea base de Node-RED:", base_p)
    except (ValueError, TypeError, KeyError):
        print("Mensaje inválido en", topic)

def conectar_mqtt():
    if MQTTClient is None or not conectar_wifi():
        led_verde.value(0)
        return None
    try:
        cid = b"gridsense-" + ubinascii.hexlify(machine.unique_id())
        c = MQTTClient(cid, C.BROKER, keepalive=60)
        c.set_callback(al_recibir)
        c.connect()
        for sub in ("rele", "sim_potencia", "fuente", "config_tarifa", "config_muestras",
                    "config_auto_apagado", "config_limite_apagado", "config_anticiclo", "config_umbral_comp", "recalibrar", "linea_base"):
            c.subscribe((C.TOPIC + "/" + sub).encode())
        print("MQTT OK:", C.BROKER)
        led_verde.value(1)
        return c
    except OSError as e:
        print("MQTT: no conecta con", C.BROKER, "-", e, "(reintento en 15 s)")
        led_verde.value(0)
        return None

# ---------------- Línea base y anomalías ----------------
def evaluar(p):
    """Se llama solo con el equipo encendido y una lectura válida. Devuelve z."""
    global t_comp, muestras, base_p, origen_base, seguidas, en_alerta, msg_alerta
    ahora = time.ticks_ms()

    # Compresor detenido (termostato o arranque): no se aprende ni se evalúa
    if p < UMBRAL_COMP_W:
        t_comp = None
        seguidas = 0
        return 0.0
    if t_comp is None:
        t_comp = ahora
    if time.ticks_diff(ahora, t_comp) < ESTABLE_S * 1000:
        return 0.0                 # se ignora el pico de arranque

    # Aprendizaje: solo con la potencia estable
    if base_p is None:
        if muestras:
            m = sum(muestras) / len(muestras)
            if abs(p - m) > 0.15 * m:
                muestras = []      # la potencia cambió: se vuelve a empezar
        muestras.append(p)
        if len(muestras) >= limite_muestras:
            media = sum(muestras) / len(muestras)
            desvio = (sum((x - media) ** 2 for x in muestras) / len(muestras)) ** 0.5
            base_p = [media, max(desvio, media * 0.05)]
            origen_base = "local"
            muestras = []
            guardar_base()
            print("Línea base aprendida: %.1f W (±%.1f W)" % (base_p[0], base_p[1]))
            publicar(cliente, "alerta", {"msg": "Línea base aprendida: %d W" % round(base_p[0])})
        return 0.0

    # Evaluación
    media, desvio = base_p
    z = (p - media) / desvio
    seguidas = seguidas + 1 if abs(z) > C.Z_LIMITE else 0
    alerta = seguidas >= 3

    if alerta and not en_alerta:
        msg_alerta = "Consumo alto" if z > 0 else "Consumo bajo"
        print("ALERTA:", msg_alerta, "z =", round(z, 1))
        publicar(cliente, "alerta", {"msg": msg_alerta, "valor": p, "normal": media, "z": round(z, 1)})
    elif not alerta and en_alerta:
        msg_alerta = "Normal"
        publicar(cliente, "alerta", {"msg": "Valores normalizados", "valor": p, "normal": media})
    en_alerta = alerta

    if auto_apagar and seguidas >= limite_apagado:
        apagar()
        msg_alerta = "Apagado preventivo: %d lecturas fuera de rango" % seguidas
        print(">>>", msg_alerta)
        publicar(cliente, "alerta", {"msg": msg_alerta, "valor": p, "normal": media, "z": round(z, 1)})
        seguidas = 0
        en_alerta = False
    return z

# ---------------- Bucle principal ----------------
cliente = conectar_mqtt()
t_reintento = time.ticks_ms()

while True:
    t0 = time.ticks_ms()

    if cliente is None and time.ticks_diff(t0, t_reintento) > 15000:
        t_reintento = t0
        cliente = conectar_mqtt()
    if cliente:
        try:
            cliente.check_msg()
        except OSError:
            print("MQTT: conexión interrumpida")
            cliente = None
            led_verde.value(0)

    if pedido_on:
        encender()                 # enciende cuando termina el anticiclado

    dt = time.ticks_diff(t0, t_lectura) / 1000.0
    t_lectura = t0

    # Lectura
    p_pzem = leer_potencia_pzem()
    if fuente_lectura == "pzem":
        lectura_ok = p_pzem is not None
        p = p_pzem if lectura_ok else 0.0
    else:
        lectura_ok = True
        p = potencia_objetivo if rele_on else 0.0

    # Evaluación (solo con el equipo encendido y lectura válida)
    if rele_on and lectura_ok:
        energia_kwh += p * dt / 3600000.0
        z = evaluar(p)
    else:
        z = 0.0
        seguidas = 0
        en_alerta = False
        t_comp = None

    led_alerta.value(1 if en_alerta else 0)
    led_carga.value(1 if (rele_on and p >= UMBRAL_CARGA_W) else 0)

    # V, I, f y FP: reales con PZEM; fijos en simulación
    if fuente_lectura == "pzem" and p_pzem is not None and pzem_ult is not None:
        v_val, i_val, f_val, fp_val = pzem_ult["v"], pzem_ult["i"], pzem_ult["f"], pzem_ult["fp"]
    else:
        v_val, f_val = 220.0, 50.0
        fp_val = 0.9 if p > 0 else 0.0
        i_val = p / (v_val * 0.9) if p > 0 else 0.0

    if base_p is not None:
        media_val = base_p[0]
        u_max = round(base_p[0] + C.Z_LIMITE * base_p[1], 1)
        u_min = round(max(0.0, base_p[0] - C.Z_LIMITE * base_p[1]), 1)
        calibrando = 0
    else:
        media_val = 0.0
        u_max = None
        u_min = None
        calibrando = 1 if rele_on else 0

    if calibrando:
        m_txt = "Calibrando"
    elif en_alerta:
        m_txt = "Alto" if z > 0 else "Bajo"
    else:
        m_txt = "Normal"

    datos = {
        "v": round(v_val, 1),
        "i": round(i_val, 3),
        "p": round(p, 1),
        "e": round(energia_kwh, 4),
        "f": round(f_val, 1),
        "fp": round(fp_val, 2),
        "fuente": fuente_lectura,
        "pzem_ok": 1 if p_pzem is not None else 0,
        "r": 1 if rele_on else 0,
        "c": round(energia_kwh * C.TARIFA, 2),
        "a": 1 if en_alerta else 0,
        "m": m_txt,
        "msg": msg_alerta,
        "med": round(media_val, 1),
        "ux": u_max,
        "un": u_min,
        "cal": calibrando,
        "base": origen_base,
        "consecutivas": seguidas,
        "auto_apagado": 1 if auto_apagar else 0,
        "limite_apagado": limite_apagado,
        "anticiclo": ANTI_CICLO_S,
        "umbral_comp": UMBRAL_COMP_W,
        "pend": 1 if pedido_on else 0,
        "espera": segundos_espera() if pedido_on else 0
    }
    publicar(cliente, "medicion", datos)

    while time.ticks_diff(time.ticks_ms(), t0) < 1000:
        time.sleep_ms(50)

