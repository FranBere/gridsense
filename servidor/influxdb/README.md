# InfluxDB 2 para GridSense

1. Iniciar `influxd` y entrar a `http://localhost:8086`.
2. En la configuración inicial crear:
   - **Organización:** `gridsense`
   - **Bucket:** `gridsense`
3. En **Load Data → API Tokens**, generar un token de lectura y escritura para el bucket `gridsense` (por ejemplo, con el nombre `GridSense-NodeRED`).
4. En Node-RED, abrir el nodo de configuración **InfluxDB local** (versión 2.0, URL `http://localhost:8086`) y pegar el token.

Los datos se guardan en el measurement `aire` (una lectura por segundo) con:

- **Campos:** `v`, `i`, `p`, `e`, `f`, `fp`, `costo`, `rele`, `media`, `umbral_max`, `umbral_min`, `consecutivas`
- **Etiquetas:** `equipo`, `estado`, `alerta`, `fuente`

> El token **no** se sube al repositorio: Node-RED lo guarda en `flows_cred.json`, que está en el `.gitignore`.
