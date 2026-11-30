# =============================================================================
#  GridSense · Monitor y control de consumo de un aire acondicionado
#  config.py · Configuración del firmware del ESP32 (MicroPython 1.29)
# -----------------------------------------------------------------------------
#  Proyecto  : Técnicas Digitales 4 · DIIT · Universidad Nacional de La Matanza
#  Autores   : Lucas Fuentes · Franco Berecoechea
#  Docente   : Prof. Alejandro Fourcade
#  Hardware  : ESP32 DOIT DevKit V1 · PZEM-004T 100A V4.0 · SSR-60DA
#  Versión   : 1.0 · Noviembre de 2026
# -----------------------------------------------------------------------------
#  Antes de cargar en el ESP32, completar la red WiFi y la IP de la PC que
#  corre Mosquitto. Los valores de la red de este archivo son de ejemplo:
#  no subir al repositorio datos reales de WiFi ni contraseñas.
# =============================================================================

# ---------------------------------------------------------------- Red y MQTT
WIFI_SSID = "TuRed"            # red WiFi de 2,4 GHz
WIFI_PASS = "TuClave"          # contraseña de la red
BROKER = "192.168.1.X"         # IP de la PC con Mosquitto (puerto 1883)

TOPIC = "gridsense/aire"       # prefijo de los temas MQTT
TARIFA = 150                   # $ por kWh (se puede cambiar desde el tablero)

# ------------------------------------------------------------------- Salidas
PIN_RELE = 26                  # SSR-60DA, borne 3 (+)
PIN_LED_VERDE = 25             # LED verde: red / conexión MQTT
PIN_LED_ALERTA = 32            # LED rojo: fuera de rango
PIN_LED_CARGA = 33             # LED amarillo: carga activa

# ------------------------------------------- PZEM-004T 100A V4.0 (UART2, 9600)
PIN_PZEM_TX = 17               # TX del ESP32 -> RX del PZEM
PIN_PZEM_RX = 16               # RX del ESP32 <- TX del PZEM

# --------------------------------------------- Simulación, umbrales y tiempos
POT_SIMULADA_W = 900.0         # potencia inicial del modo Simulación (W)
UMBRAL_CARGA_W = 20            # W: por encima se enciende el LED "Carga activa"
UMBRAL_COMP_W = 300            # W: por encima el compresor está en marcha (aprende y evalúa)
ESTABLE_S = 5                  # s de compresor en marcha antes de aprender o evaluar
MUESTRAS_BASE = 20             # lecturas estables para aprender la línea base
ANTI_CICLO_S = 180             # s mínimos entre un apagado y el siguiente encendido
Z_LIMITE = 3                   # desvíos estándar tolerados (puntaje Z)

# Para pruebas de banco con cargas chicas se usaron UMBRAL_CARGA_W = 0,
# UMBRAL_COMP_W = 0 y ANTI_CICLO_S = 5. También se pueden cambiar desde el tablero.