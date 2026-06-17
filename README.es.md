# Ellizz.Booking 🌸

**Sistema de reservas multicanal para pequeños negocios**

Tres canales de cliente (web, Telegram, WhatsApp) — una sola base de datos compartida. Los clientes reservan, la administradora confirma, todas las notificaciones en tiempo real.

> *Esto no es solo un salón de manicura. Es una arquitectura lista para cualquier negocio que necesite citas: barbería, dentista, coworking, restaurante, consultas online.*

---

## Arquitectura

```
Cliente ──→ 🌐 Web ──→┐
Cliente ──→ 🤖 Telegram ──→┤  SQLite  ──→ 📱 Admin Telegram
Cliente ──→ 💬 WhatsApp ──→┘  (WAL)        (confirmación)
```

Los tres canales leen y escriben en la misma base de datos. La administradora gestiona todo desde Telegram — ve solicitudes de todas partes, confirma o cancela con un solo toque.

---

## Cómo funciona

### Ciclo de vida de la reserva

```
LIBRE → RESERVADO (2 min) → PENDIENTE → CONFIRMADO
                                └→ CANCELADO
```

1. El cliente elige fecha, hora y servicio en cualquier canal
2. El horario se reserva temporalmente por 2 minutos
3. El cliente introduce su nombre y teléfono
4. La solicitud se envía a la administradora con botones de confirmar/cancelar
5. La administradora confirma → el cliente recibe notificación
6. Recordatorio automático 24 horas antes

Es imposible reservar dos veces el mismo horario: un índice único de SQLite previene conflictos a nivel de base de datos.

### Canales

**🌐 Web** — aplicación de una sola página con formulario paso a paso, calendario, Google Maps, tres idiomas (ES/EN/UK). La administradora recibe notificaciones vía Telegram Bot API con botones inline.

**🤖 Telegram** — diálogo con botones: elegir fecha → hora → servicio. Permite compartir contacto. Manejador de conversación con 6 estados.

**💬 WhatsApp** — menú numerado: `1 — reservar, 2 — precios, 3 — trabajos...`. Un autómata finito completo con memoria de sesión de 30 minutos.

---

## Tecnologías

| Componente | Tecnología |
|-----------|-----------|
| Web | Flask (Python 3.14) + SPA (HTML/CSS/JS vainilla) |
| Bot Telegram | python-telegram-bot 21.x |
| Bot WhatsApp | whatsapp-web.js + Puppeteer |
| Base de datos | SQLite (WAL, un solo archivo) |
| Servidor | nginx + gunicorn + Let's Encrypt |

---

## Funcionalidades

- **Sin conflictos**: el índice único `uniq_active_slot` evita reservas dobles
- **Tiempo de reserva**: las solicitudes incompletas se cancelan tras 2 minutos
- **Días bloqueados**: la administradora bloquea un día — todas las solicitudes pendientes se cancelan automáticamente
- **Lista negra**: usuarios bloqueados no pueden reservar
- **Límites de velocidad**: 5s entre acciones en Telegram, 5 peticiones/min en la API
- **Recordatorios**: 24 horas antes de la cita vía ambos bots
- **CRM**: perfiles de clientes con estadísticas de visitas, notas, etiquetas
- **Multilenguaje**: español, ucraniano, inglés (web)
- **Portafolio**: la administradora sube fotos desde Telegram → se publican en la web y en ambos bots

---

## Universalización

Esta arquitectura no está atada a la manicura. Cambia los nombres de servicios, los horarios y los textos de bienvenida — y obtienes un sistema listo para:

| Negocio | Ejemplo |
|---------|---------|
| 🪑 Barbería | Cortes, afeitados, peinados |
| 🦷 Dentista | Limpieza, tratamiento, blanqueamiento |
| 💻 Coworking | Reserva de mesas y salas |
| 🍽️ Restaurante | Reserva de mesas |
| 🧘 Yoga | Reserva de clases |
| 📞 Consultas online | Abogados, psicólogos, tutores |
| 🚗 Taller | Citas de mantenimiento |

Qué cambiar:
- `config.py`: horarios, días laborables, ventana de reserva
- `locales.py`: nombres de servicios, textos de bienvenida
- Una línea en la BD o `.env`: `SERVICES`

---

## Despliegue

```bash
git clone https://github.com/Subrayua/ellizz-nails
cd ellizz-nails

# Python (bot + web)
python3 -m venv venv-bot
venv-bot/bin/pip install -r bot/requirements.txt
python3 -m venv venv-web
venv-web/bin/pip install -r web/requirements.txt

# Node.js (WhatsApp)
cd whatsapp && npm install

# Configurar archivos .env (bot, web, whatsapp)
# Luego ejecutar:
systemctl start ellizz-bot           # Bot Telegram
cd whatsapp && node bot.js           # Bot WhatsApp
venv-web/bin/gunicorn -w 2 -b 127.0.0.1:5000 app:app  # Web
```

**Variables de entorno:**

| Variable | Para | Descripción |
|----------|------|-------------|
| `TELEGRAM_BOT_TOKEN` | bot, web, whatsapp | Token de BotFather |
| `ADMIN_USERNAME` | bot | Usuario de Telegram de la administradora |
| `ADMIN_NUMBER` | whatsapp | Número de WhatsApp de la administradora |
| `ADMIN_CHAT_ID` | bot, web | Chat ID (auto-detectado) |
| `DB_PATH` | todos | Ruta al archivo SQLite |
| `CHROME_PATH` | whatsapp | Ruta a Chrome para Puppeteer |

---

## Estructura del proyecto

```
├── bot/          # Bot de Telegram (Python)
│   ├── bot.py          # Punto de entrada
│   ├── handlers/       # start.py, booking.py, admin.py
│   ├── services/       # booking_service, notification_service, photo_service
│   └── keyboards/      # Teclados inline y de respuesta
├── web/          # Web + API (Flask)
│   ├── app.py          # Endpoints + archivos estáticos
│   └── static/         # index.html + imágenes
├── whatsapp/     # Bot de WhatsApp (Node.js)
│   └── bot.js          # Máquina de estados + comandos admin
└── data/         # Base de datos SQLite (un solo archivo)
```

---

## Sobre el proyecto

Creado para un salón de manicura real en Parla, Madrid. Toda la lógica está probada con clientes reales: el bot recibe solicitudes a diario, la administradora confirma vía Telegram, los clientes reciben notificaciones por WhatsApp.

**Licencia:** MIT
