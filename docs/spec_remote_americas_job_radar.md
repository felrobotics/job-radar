# Remote Americas Job Radar

## Especificación funcional y técnica para construir el MVP con Claude Code

**Objetivo:** construir una aplicación local en Python que descubra
vacantes de Machine Learning, AI y Data Science publicadas directamente
por empresas que aceptan trabajo remoto desde América Latina,
especialmente Colombia.

**Modo de ejecución:** manual, bajo demanda. No implementar cron,
Airflow, APScheduler, workers ni ejecución periódica.

------------------------------------------------------------------------

## 1. Contexto y problema

La búsqueda tradicional en LinkedIn suele mostrar muchas posiciones de
consultoras, staffing y outsourcing (por ejemplo, empresas que contratan
talento para asignarlo a clientes). El objetivo de este proyecto es
encontrar oportunidades de contratación directa con empresas de
producto, SaaS, fintech, AI y startups internacionales.

Una señal geográfica especialmente valiosa es que una oferta indique:

-   `Remote, Americas`
-   `Remote - Americas`
-   `Americas (US time zones)`
-   `Americas time zones`
-   `US time zone overlap`
-   `LATAM` / `Latin America`
-   `Worldwide` / `Global` / `Any country`
-   `Colombia` o una lista explícita de países que incluya Colombia

La mención de `Americas` es una señal de que la empresa podría aceptar
candidatos fuera de Estados Unidos, pero **no demuestra por sí sola que
Colombia sea elegible**. El sistema debe distinguir entre elegibilidad
confirmada y probable, conservar el texto geográfico original y evitar
afirmaciones no verificadas.

`US time zones` normalmente indica que el trabajador puede estar en otro
país, pero debe trabajar o solaparse con horarios de Estados Unidos.
Colombia (UTC-5) suele tener un solapamiento práctico con horarios
estadounidenses, pero cada oferta debe evaluarse según sus requisitos
concretos.

## 2. Resultado esperado

Una aplicación web local, ejecutada desde el computador del usuario, con
Streamlit como interfaz.

Flujo de uso:

1.  El usuario inicia la aplicación desde la terminal.
2.  Abre el dashboard en su navegador.
3.  Presiona **Search for jobs** para ejecutar una búsqueda manual.
4.  El sistema obtiene/actualiza el listado de empresas y consulta sus
    tableros públicos de Ashby.
5.  Clasifica las vacantes por ubicación, elegibilidad geográfica,
    familia de cargo, seniority, tecnologías y salario.
6.  Guarda los resultados en SQLite.
7.  El usuario explora, filtra y abre las vacantes desde el dashboard.
8.  En otra ocasión puede ejecutar una nueva búsqueda manual y comparar
    los resultados con los almacenados.

Debe existir también un modo **Explore saved jobs**, que muestre lo ya
guardado sin volver a consultar las fuentes.

## 3. Fuentes de datos

### 3.1 Directorio de empresas Ashby de Deriverge

Directorio compartido durante la conversación:

https://deriverge.com/tools/companies-using-ashby/

Se indicó en la investigación que el directorio reunía aproximadamente
3.505 empresas con tableros públicos de Ashby. Este número es una
referencia observada durante la conversación, no un valor fijo: la
aplicación debe obtener el listado actual y no codificar el total.

Propósito: - Descubrir compañías que utilizan Ashby. - Obtener el
identificador/slug de cada tablero público. - Construir el registro
local de empresas.

**Importante:** inspeccionar el HTML, los enlaces, la estructura de la
página y las posibles fuentes de datos del directorio antes de
implementar el extractor. No asumir que su estructura o endpoints
permanecerán estables. Implementar paginación si existe y registrar
errores. Si la extracción automática no es fiable, permitir importar un
CSV de empresas como alternativa.

Campos mínimos de empresa: - `company_name` - `ashby_slug` -
`careers_url` - `directory_source` - `discovered_at` -
`last_checked_at` - `active` (si se puede determinar)

### 3.2 API pública de publicación de vacantes de Ashby

Documentación oficial:
https://developers.ashbyhq.com/docs/public-job-posting-api

Endpoint de ejemplo:

``` text
https://api.ashbyhq.com/posting-api/job-board/{company_slug}?includeCompensation=true
```

Ejemplo conceptual con `curl`:

``` bash
curl "https://api.ashbyhq.com/posting-api/job-board/montecarlodata?includeCompensation=true"
```

La API pública puede devolver información como: - título - ubicación -
ubicaciones secundarias - tipo de lugar de trabajo - indicador remoto -
descripción en texto - fecha de publicación - URL de la vacante - URL de
aplicación - compensación, cuando esté disponible

No asumir que todos los tableros devuelven todos los campos ni que el
esquema es inmutable. Validar y normalizar las respuestas con Pydantic.
Manejar respuestas vacías, errores HTTP, timeouts y cambios de esquema.

No utilizar scraping del HTML de cada oferta si la API pública
proporciona los datos necesarios.

### 3.3 Otras fuentes futuras

El MVP debe concentrarse en Ashby. Diseñar interfaces de conectores para
permitir agregar Greenhouse y Lever más adelante, pero **no implementar
esos conectores en la primera versión**.

## 4. Perfiles profesionales que debe detectar

Incluir sinónimos y variantes de títulos. La clasificación debe ser
flexible y configurable mediante YAML.

### Machine Learning / Applied Science

-   Senior Machine Learning Engineer
-   Machine Learning Engineer
-   Applied Machine Learning Engineer
-   Applied Scientist
-   Machine Learning Scientist
-   Research Scientist
-   ML Platform Engineer
-   MLOps Engineer
-   ML Infrastructure Engineer
-   Recommender Systems Engineer
-   Search / Ranking Engineer

### Data Science

-   Senior Data Scientist
-   Data Scientist
-   Applied Data Scientist
-   Product Data Scientist
-   Decision Scientist
-   Research Data Scientist
-   Quantitative Data Scientist
-   Data Science Manager (opcional; clasificar por separado)

### AI / LLM / Agentic Systems

-   Senior AI Engineer
-   AI Engineer
-   Applied AI Engineer
-   LLM Engineer
-   Agentic AI Engineer
-   AI Platform Engineer
-   AI Research Engineer
-   Generative AI Engineer
-   AI Evaluation Engineer
-   Evals Engineer

### Data Engineering (categoría secundaria)

-   Senior Data Engineer
-   Data Engineer
-   Analytics Engineer
-   Data Platform Engineer

La interfaz debe permitir activar/desactivar familias de cargos. La
prioridad principal es Senior ML Engineer, Applied AI Engineer y Senior
Data Scientist.

## 5. Clasificación geográfica

La ubicación es uno de los atributos más importantes del producto. Crear
un clasificador basado en reglas, auditable y configurable. No usar un
LLM de pago como dependencia del MVP.

### 5.1 Estados de elegibilidad

Utilizar, como mínimo, estos valores:

  -----------------------------------------------------------------------
  Estado                              Significado
  ----------------------------------- -----------------------------------
  `CONFIRMED_COLOMBIA`                Colombia aparece explícitamente
                                      entre los países o ubicaciones
                                      admitidos

  `CONFIRMED_LATAM`                   La oferta indica explícitamente
                                      LATAM / Latin America como región
                                      elegible

  `AMERICAS_UNVERIFIED`               Indica Americas, pero no confirma
                                      los países admitidos

  `US_TIMEZONE_REQUIRED`              Exige solapamiento con horario
                                      estadounidense; país elegible aún
                                      no confirmado

  `WORLDWIDE_UNVERIFIED`              Dice Worldwide / Global / Any
                                      country, pero existen posibles
                                      restricciones legales o de nómina

  `COUNTRY_LIST_REVIEW`               Lista de países detectada;
                                      comprobar si incluye Colombia

  `NORTH_AMERICA_ONLY`                La oferta parece limitarse a
                                      Estados Unidos/Canadá u otra
                                      definición restringida de
                                      Norteamérica

  `US_ONLY`                           Exclusivamente Estados Unidos

  `NOT_REMOTE_OR_UNCLEAR`             No se detecta condición remota o la
                                      información es insuficiente
  -----------------------------------------------------------------------

Los estados pueden ampliarse, pero deben mantenerse separados:
`Americas` no equivale a `LATAM`, y `US time zones` es una condición
horaria, no una confirmación de elegibilidad por país.

### 5.2 Palabras y expresiones a detectar

-   `Remote, Americas`
-   `Remote - Americas`
-   `Americas`
-   `Americas (US time zones)`
-   `Americas time zones`
-   `North American time zones`
-   `US time zones`
-   `US time zone overlap`
-   `EST overlap`
-   `Eastern Time`
-   `UTC-5`
-   `LATAM`
-   `Latin America`
-   `South America`
-   `Worldwide`
-   `Global`
-   `Any country`
-   `Colombia`
-   `Mexico`
-   `Brazil`
-   `Argentina`

No clasificar una oferta como `CONFIRMED_COLOMBIA` simplemente porque
mencione Americas, US time zones, North America o que sea remote.

### 5.3 Guardar evidencia

Por cada vacante guardar: - `location_raw`: texto geográfico original. -
`workplace_type_raw`: modalidad original. - `eligibility_status`:
clasificación del sistema. - `eligibility_reason`: explicación breve de
la regla aplicada. - `eligible_countries`: lista de países, únicamente
si se extrae de evidencia explícita. - `timezone_requirement`: requisito
horario detectado. - `eligibility_confidence`: valor cualitativo (por
ejemplo, high/medium/low), sin presentarlo como probabilidad
estadística.

Mostrar siempre el texto original junto a la clasificación para que el
usuario pueda verificarla.

## 6. Extracción y normalización de otros atributos

### Seniority

Clasificar como: - Intern / Junior - Mid-level - Senior - Staff /
Principal - Manager / Director - Unknown

No inferir seniority exclusivamente por años de experiencia si el título
no lo indica. La descripción puede aportar evidencia adicional.

### Tecnologías y competencias

Extraer menciones de una lista configurable, incluyendo:

**Lenguajes y ML:** Python, SQL, PyTorch, TensorFlow, scikit-learn,
XGBoost.

**ML systems / MLOps:** MLflow, Airflow, Kubeflow, Feast, model
monitoring, model serving, feature stores.

**Data:** Spark, Databricks, Snowflake, dbt, Kafka, BigQuery, Redshift.

**AI / LLM:** LLM, RAG, embeddings, vector databases, agents, agentic
AI, evaluation, LLM-as-a-judge, fine-tuning, LangChain, LlamaIndex.

**Cloud:** AWS, GCP, Azure, SageMaker, Bedrock.

Guardar coincidencias como lista normalizada y conservar descripción
original.

### Salario

Cuando exista compensación: - Extraer mínimo, máximo y moneda. -
Conservar el texto original. - Identificar periodicidad (hora, mes, año)
si está indicada. - No convertir a COP/USD sin registrar la tasa de
cambio y la fecha usada. - No asumir que salario base, bonus y equity
son equivalentes. - Si la moneda o periodicidad es ambigua, marcar como
`salary_unparsed`.

El objetivo salarial de búsqueda del usuario es aproximadamente USD
6.000--8.000 mensuales o superior. Es un filtro de preferencia, no un
criterio para descartar automáticamente ofertas sin salario publicado.

### Tipo de empresa / contratación

Permitir una clasificación manual o basada en señales: - Product
company - SaaS - Fintech - AI company - Startup - Consulting - Staffing
/ recruiting - Unknown

No inferir que una empresa contrata directamente solo porque utiliza
Ashby. El ATS es una herramienta de selección, no una garantía de
modalidad contractual.

## 7. Puntuación de relevancia

Calcular una puntuación de 0 a 100 como ayuda para ordenar, no como
verdad absoluta.

  Criterio                                          Puntos
  ---------------------------------------------- ---------
  Colombia explícitamente admitida                      30
  Seniority compatible                                  15
  Cargo relacionado con ML / AI / Data Science          20
  Compensación dentro del objetivo                      15
  Contratación directa / empresa de producto            10
  Tecnologías relevantes para el perfil                 10
  **Total**                                        **100**

Reglas: - No asignar puntos de elegibilidad confirmada a `Americas` sin
países explícitos. - Una oferta `AMERICAS_UNVERIFIED` puede recibir
puntos de relevancia, pero debe aparecer claramente como pendiente de
confirmar. - No penalizar fuertemente una oferta que no publique
salario. - Mostrar desglose de puntuación y razones. - Hacer pesos
configurables en `config/settings.yaml`.

## 8. Dashboard Streamlit

Interfaz clara, rápida y orientada a explorar oportunidades.

### Página principal

Mostrar métricas: - Total de empresas descubiertas. - Tableros
consultados correctamente. - Vacantes obtenidas. - Vacantes
relevantes. - Vacantes con Colombia confirmada. - Vacantes Americas
pendientes de confirmar. - Vacantes nuevas desde la búsqueda anterior.

Botones: - **Discover / Update companies**: actualizar directorio de
empresas. - **Search for jobs**: consultar los tableros y procesar
vacantes. - **Explore saved jobs**: navegar resultados almacenados sin
hacer llamadas externas.

Mostrar progreso durante la consulta, cantidad procesada y errores. La
búsqueda puede tardar; permitir cancelar de forma segura si es viable y
conservar los resultados parciales.

### Filtros

-   Estado geográfico.
-   Título / familia de cargo.
-   Seniority.
-   Empresa.
-   Tipo de empresa.
-   Tecnologías.
-   Salario mínimo/máximo.
-   Fecha de publicación.
-   Solo vacantes nuevas.
-   Solo vacantes no revisadas.

### Tabla de resultados

Columnas sugeridas: - Score - Job title - Company - Location raw -
Eligibility status - Seniority - Salary - Published date -
Technologies - Job URL / Apply URL

Cada resultado debe permitir: - Abrir descripción o URL original. -
Marcar como Saved. - Marcar como Applied. - Marcar como Not relevant. -
Añadir notas personales. - Marcar elegibilidad como verificada
manualmente y registrar la fuente/fecha de verificación.

No ocultar las vacantes de elegibilidad incierta: deben poder filtrarse
y revisarse.

### Vistas

1.  Dashboard
2.  Search results
3.  Saved jobs
4.  Companies
5.  Search history / run details

## 9. Persistencia y deduplicación

Usar SQLite para el MVP.

Tablas sugeridas:

### `companies`

-   `id`
-   `name`
-   `ashby_slug` (unique)
-   `careers_url`
-   `source`
-   `first_seen_at`
-   `last_seen_at`
-   `last_checked_at`
-   `active`

### `jobs`

-   `id`
-   `company_id`
-   `ashby_job_id` (si está disponible)
-   `title`
-   `location_raw`
-   `secondary_locations_json`
-   `workplace_type_raw`
-   `is_remote`
-   `description_plain`
-   `published_at`
-   `job_url`
-   `apply_url`
-   `salary_raw`
-   `salary_min`
-   `salary_max`
-   `salary_currency`
-   `salary_period`
-   `job_family`
-   `seniority`
-   `technologies_json`
-   `eligibility_status`
-   `eligibility_reason`
-   `eligible_countries_json`
-   `timezone_requirement`
-   `relevance_score`
-   `first_seen_at`
-   `last_seen_at`
-   `last_fetched_at`
-   `is_open`

Crear una clave única estable para evitar duplicados. Preferir el ID de
vacante de Ashby; si no existe, usar una combinación estable de company
slug + job URL/título. No duplicar una vacante en cada ejecución.

### `job_reviews`

-   `job_id`
-   `status` (`SAVED`, `APPLIED`, `REJECTED`, `NOT_RELEVANT`, `REVIEW`)
-   `notes`
-   `manual_country_confirmation`
-   `manual_verification_source`
-   `updated_at`

### `search_runs`

-   `id`
-   `started_at`
-   `finished_at`
-   `companies_attempted`
-   `companies_succeeded`
-   `jobs_fetched`
-   `new_jobs`
-   `errors_count`
-   `status`

Mantener historial de ejecuciones manuales.

## 10. Estructura sugerida del repositorio

``` text
remote-americas-job-radar/
├── README.md
├── pyproject.toml
├── requirements.txt
├── .env.example
├── .gitignore
├── config/
│   ├── settings.yaml
│   ├── job_titles.yaml
│   ├── location_keywords.yaml
│   └── technology_keywords.yaml
├── data/
│   └── .gitkeep
├── src/
│   └── job_radar/
│       ├── __init__.py
│       ├── config.py
│       ├── models.py
│       ├── discovery/
│       │   ├── __init__.py
│       │   └── deriverge.py
│       ├── collectors/
│       │   ├── __init__.py
│       │   └── ashby.py
│       ├── classifiers/
│       │   ├── __init__.py
│       │   ├── location.py
│       │   ├── job_title.py
│       │   ├── seniority.py
│       │   ├── salary.py
│       │   └── technologies.py
│       ├── scoring/
│       │   ├── __init__.py
│       │   └── relevance.py
│       ├── storage/
│       │   ├── __init__.py
│       │   └── database.py
│       └── pipeline.py
├── dashboard/
│   ├── app.py
│   └── pages/
├── tests/
│   ├── test_location_classifier.py
│   ├── test_job_title_classifier.py
│   ├── test_salary_parser.py
│   ├── test_scoring.py
│   └── test_ashby_parser.py
└── scripts/
    └── import_companies.py
```

Se puede ajustar la estructura si Claude Code encuentra una solución más
sencilla, pero mantener separación entre discovery, collection,
classification, scoring, storage y UI.

## 11. Stack tecnológico

Mantener el MVP local y sin infraestructura innecesaria:

  Componente             Tecnología
  ---------------------- ----------------------------------
  Lenguaje               Python
  HTTP client            `httpx`
  Validación / schemas   Pydantic
  Procesamiento          Pandas (solo donde aporte valor)
  Configuración          YAML
  Base de datos          SQLite
  Dashboard              Streamlit
  Testing                Pytest
  Logging                logging estándar de Python

No incluir inicialmente: - Airflow - Cron - APScheduler - Celery /
workers - AWS / cloud deployment - PostgreSQL - MLflow - LLM APIs de
pago - Scraping del HTML de cada oferta si Ashby API es suficiente

### 11.1 Implementation rules (decided 2026-11-27)

| Topic | Decision |
|---|---|
| Python | 3.13 (pinned in `.python-version`) |
| Package / env manager | `uv`; local virtual env in `.venv/`; deps in `pyproject.toml` + `uv.lock` (no `requirements.txt`) |
| Install | `uv sync` |
| Run app | `uv run streamlit run dashboard/app.py` |
| Lint + format | `ruff` (`uv run ruff check`, `uv run ruff format`), line length 100 |
| Type checking | `mypy --strict` on `src/` (`uv run mypy`); full type hints everywhere |
| Tests | `pytest` (`uv run pytest`); unit tests for the keyword filters |
| Database | Standard-library `sqlite3`, hand-written SQL in a single storage module; no ORM |
| Models | Pydantic for API responses and rows |
| HTTP | `httpx`, bounded concurrency (default 4), timeouts and limited retries with backoff |
| Language | English for code, comments, UI, README and docs |
| Version control | git, `main` branch; `data/` and SQLite files are git-ignored |
| Classification | Simple keyword filters from YAML (location, job family, seniority, technologies); no LLM, no precedence engine, no score in the MVP |
| Company list | `https://deriverge.com/tools/data/ats/ashby.json` (CC BY 4.0), with CSV import as fallback |

## 12. Requisitos no funcionales

-   Ejecución manual únicamente.
-   Sin tareas en background ni llamadas periódicas.
-   Respetar rate limits y evitar solicitudes agresivas.
-   Configurar timeouts y reintentos limitados con backoff.
-   Procesar empresas por lotes y mostrar progreso.
-   No detener toda la ejecución por un tablero inválido.
-   Registrar errores por empresa y permitir reintentar.
-   Guardar resultados parciales si se interrumpe la búsqueda.
-   No sobrescribir las notas ni el estado manual de una vacante al
    actualizar datos.
-   No enviar solicitudes de aplicación automáticamente.
-   No enviar mensajes a recruiters automáticamente.
-   No almacenar credenciales ni datos personales innecesarios.
-   Mantener URLs originales y fuentes para auditar cada resultado.

## 13. Testing: casos geográficos obligatorios

Crear tests unitarios que aseguren, como mínimo:

  -----------------------------------------------------------------------------------
  Texto de ubicación                              Resultado esperado
  ----------------------------------------------- -----------------------------------
  `Remote, Americas`                              `AMERICAS_UNVERIFIED`

  `Americas (US time zones)`                      `US_TIMEZONE_REQUIRED` o estado
                                                  combinado equivalente

  `Remote - LATAM`                                `CONFIRMED_LATAM`

  `Remote - Colombia`                             `CONFIRMED_COLOMBIA`

  `Remote - Worldwide`                            `WORLDWIDE_UNVERIFIED`

  `Remote - United States`                        `US_ONLY`

  `Remote - US and Canada`                        `NORTH_AMERICA_ONLY`

  `Remote - Americas: Brazil, Mexico, Colombia`   `CONFIRMED_COLOMBIA`

  `Remote (must overlap 4 hours with EST)`        `US_TIMEZONE_REQUIRED`

  `Remote` sin más detalle                        `NOT_REMOTE_OR_UNCLEAR` o estado
                                                  remoto no especificado
  -----------------------------------------------------------------------------------

Si la oferta incluye tanto región como horario, almacenar ambos
atributos. No forzar toda la información en una sola etiqueta.

## 14. Estrategia de implementación por fases

### Fase 1 --- MVP de extracción

1.  Crear proyecto Python y entorno virtual.
2.  Implementar cliente HTTP para Ashby.
3.  Probar con 5--10 empresas conocidas.
4.  Validar el esquema real de respuesta.
5.  Implementar importación/descubrimiento del directorio Deriverge.
6.  Consultar empresas por lotes.
7.  Persistir empresas y vacantes en SQLite.

**Criterio de aceptación:** obtener y guardar vacantes reales de un
conjunto de empresas, con enlaces originales y sin duplicados.

### Fase 2 --- Clasificadores

1.  Implementar ubicación y elegibilidad.
2.  Implementar título, familia de cargo y seniority.
3.  Extraer tecnologías.
4.  Parsear salarios cuando sea posible.
5.  Implementar puntuación explicable.
6.  Añadir tests unitarios.

**Criterio de aceptación:** clasificar correctamente los casos
geográficos de la sección 13 y explicar por qué cada vacante recibió su
etiqueta.

### Fase 3 --- Dashboard

1.  Crear interfaz Streamlit.
2.  Implementar botones manuales.
3.  Mostrar progreso y errores.
4.  Añadir filtros y tabla.
5.  Implementar Saved / Applied / Not relevant y notas.
6.  Crear vista de empresas y ejecuciones.

**Criterio de aceptación:** el usuario puede ejecutar una búsqueda,
explorar resultados, filtrar y abrir ofertas desde el navegador.

### Fase 4 --- Escalado y calidad

1.  Ampliar a todos los tableros disponibles.
2.  Medir tasa de éxito por empresa.
3.  Mejorar manejo de errores y reintentos.
4.  Detectar vacantes nuevas y vacantes cerradas.
5.  Mejorar extracción de compensación.
6.  Optimizar consultas y rendimiento.

**Criterio de aceptación:** una ejecución completa no se cae por errores
aislados y produce un resumen de cobertura y calidad.

## 15. Empresas y ofertas de ejemplo para pruebas

Usar estos casos como semillas de prueba, no como garantía de que las
vacantes sigan abiertas:

-   Monte Carlo --- Applied AI Engineer, Remote Americas:
    https://jobs.ashbyhq.com/montecarlodata/bee6315c-3bc5-49b8-a6c0-1c36b3b59de6
-   RevenueCat --- Senior Data Scientist, Product:
    https://jobs.ashbyhq.com/revenuecat/22cccdd0-817d-460f-9f9d-a3d0ab3e6e2b
-   Nous Research --- Machine Learning Engineer, Evals:
    https://jobs.ashbyhq.com/nousresearch/1e647dc1-e69c-4764-8a02-7244b8faee0b
-   Nous Research --- Data Engineer:
    https://jobs.ashbyhq.com/nousresearch/170e061a-5df1-420c-84df-c2d20ef93dbd

Otras empresas mencionadas durante la investigación y útiles para
comprobar tableros: - Shopify - RevenueCat - Monte Carlo - Nous
Research - Alpaca - Mimica - Tilt Finance

Verificar siempre la disponibilidad actual y las condiciones geográficas
en la página oficial antes de postularse.

## 16. Instrucciones para Claude Code

Construir el proyecto de forma incremental. Antes de escribir mucho
código:

1.  Inspeccionar las fuentes y confirmar cómo se obtiene el directorio
    de Deriverge.
2.  Consultar la documentación vigente de Ashby Public Job Posting API.
3.  Hacer una prueba real con 2--3 tableros conocidos.
4.  Mostrar ejemplos de JSON recibidos y definir los modelos Pydantic.
5.  Proponer un plan corto de implementación y comenzar por la Fase 1.

Principios de implementación: - Código modular, tipado y testeable. -
Funciones pequeñas y responsabilidades claras. - Configuración fuera del
código. - Tests para lógica de clasificación. - Logging útil para
diagnosticar fallos. - No inventar campos de la API: inspeccionar
respuestas reales. - No asumir que Deriverge ofrece una API estable:
inspeccionar la página y respetar sus condiciones de uso. - No ejecutar
búsquedas de miles de empresas sin probar primero una muestra pequeña. -
No introducir dependencias o servicios que no sean necesarios para el
MVP.

### Comandos esperados al terminar

Instalación (el proyecto puede usar `pip` o `uv`, elegir uno y
documentarlo):

``` bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Ejecutar la aplicación:

``` bash
streamlit run dashboard/app.py
```

La aplicación debe abrirse localmente en el navegador. Toda recolección
debe ocurrir únicamente cuando el usuario presione el botón
correspondiente.

------------------------------------------------------------------------

## 17. Definición de éxito

El MVP será útil si permite:

-   Descubrir un universo amplio de empresas que usan Ashby.
-   Obtener vacantes directamente de sus tableros públicos.
-   Encontrar ofertas `Americas`, `LATAM`, `Worldwide` y con requisito
    de `US time zones`.
-   Distinguir oportunidades confirmadas para Colombia de las que
    requieren verificación.
-   Identificar cargos Senior de ML, AI y Data Science.
-   Extraer tecnologías y compensación cuando estén publicadas.
-   Guardar y comparar resultados entre ejecuciones manuales.
-   Aplicar directamente en el portal oficial de cada empresa.

**Principio rector del proyecto:** encontrar empresas y oportunidades de
contratación directa que estén abiertas a profesionales ubicados en
Colombia, sin limitar la búsqueda a LinkedIn ni confundir "remote" con
"remote from anywhere".
