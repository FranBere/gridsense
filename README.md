# GridSense

**Monitor y control de consumo de un aire acondicionado con detección de consumos anómalos.**

Proyecto de Técnicas Digitales 4 · Departamento de Ingeniería e Investigaciones Tecnológicas · Universidad Nacional de La Matanza.
Autores: **Lucas Fuentes** y **Franco Berecoechea** · Profesor: Alejandro Fourcade · 2026.

![GridSense](hardware/fotos/frente.jpg)

## Qué hace

GridSense se instala entre el tomacorriente y un aire acondicionado y permite:

- Medir en tiempo real tensión, corriente, potencia, energía, frecuencia y factor de potencia, y calcular el costo en pesos según la tarifa.
- Encender y apagar el aire desde el navegador de un celular o una computadora de la red local.
- Guardar todas las lecturas y ver el consumo por hora y por día.
- Aprender el consumo normal del equipo (línea base) y avisar cuando se aparta de lo normal (puntaje Z > 3), para anticipar el mantenimiento.
- Proteger el compresor: anticiclado de 180 s y apagado preventivo opcional ante desvíos sostenidos.

Todo funciona en la red local, sin nube ni suscripciones.

## Arquitectura

```
ESP32 + PZEM-004T + SSR  --MQTT 1883-->  Mosquitto  -->  Node-RED  -->  InfluxDB
                                             |               |
                                     WebSockets 9001     HTTP 1880 (tablero y API)
                                             \_______________/
                                                Tablero web
```

| Capa | Tecnología | Función |
|---|---|---|
| Equipo | ESP32 DOIT DevKit V1 + MicroPython 1.29, PZEM-004T 100A V4.0, SSR-60DA | Mide una vez por segundo, evalúa contra la línea base y comanda el aire |
| Mensajería | Mosquitto 2 (MQTT 1883 y WebSockets 9001) | Reparte lecturas y órdenes |
| Procesamiento | Node-RED | Guarda cada lectura, calcula la línea base con 7 días de historial y sirve el tablero |
| Base de datos | InfluxDB 2 (org y bucket `gridsense`) | Guarda una lectura por segundo |
| Interfaz | Tablero HTML propio | En vivo, Historial, Aprendizaje y Configuración |

## Estructura del repositorio

```
firmware/        main.py y config.example.py (ESP32)
servidor/        flujo de Node-RED, configuración de Mosquitto, guía de InfluxDB y scripts .bat
dashboard/       index.html y librerías locales (gridsense-lib)
hardware/        planos eléctricos, lista de materiales y fotos
docs/            informe y presentación técnica
```

## Puesta en marcha

1. **InfluxDB:** crear la organización y el bucket `gridsense` y un token de lectura y escritura (ver `servidor/influxdb/README.md`).
2. **Mosquitto:** usar `servidor/mosquitto/mosquitto.conf` (listener 1883 y 9001 con WebSockets).
3. **Node-RED:** instalar `node-red-contrib-influxdb`, importar `servidor/node-red/flows.json` y cargar el token en el nodo de configuración de InfluxDB.
4. **Tablero:** copiar `dashboard/index.html` y la carpeta `gridsense-lib` a `C:\GridSense\`. Se abre en `http://IP_DE_LA_PC:1880/gridsense`.
5. **ESP32:** copiar `firmware/config.example.py` como `config.py`, completar la red WiFi y la IP de la PC, y cargar `config.py` y `main.py` con Thonny.
6. Con `servidor/scripts/iniciar-gridsense.bat` se levantan los tres servicios y se abre el tablero.

> `config.py` con datos reales y `flows_cred.json` están en el `.gitignore` y **no se suben** al repositorio.

## Conexionado

| Función | GPIO del ESP32 |
|---|---|
| SSR (borne 3 +) | 26 |
| LED red / conexión (verde) | 25 |
| LED fuera de rango (rojo) | 32 |
| LED carga activa (amarillo) | 33 |
| PZEM TX → RX2 | 16 |
| PZEM RX ← TX2 | 17 |
| Alimentación del PZEM | 3V3 y GND |

![Plano eléctrico](hardware/plano-electrico.png)

## Fotos

| Montaje | Prueba en laboratorio |
|---|---|
| ![Interior](hardware/fotos/interior.jpg) | ![Laboratorio](hardware/fotos/laboratorio.jpg) |

## Documentación

- [Informe del proyecto](docs/informe-GridSense.pdf)
- [Presentación técnica](docs/presentacion-tecnica.pptx)

En el desarrollo del código se usaron como asistentes Claude (Anthropic) y Gemini (Google).
