"""
Bot de Recordatorios - Telegram
=================================
Bot conversacional que interpreta mensajes en español natural
y gestiona recordatorios únicos, recurrentes y listas de tareas.

SETUP EN REPLIT:
1. Subir este archivo como main.py
2. En requirements.txt agregar: python-telegram-bot anthropic pytz
3. Correr
"""

import logging
import json
import os
import pytz
import anthropic
from datetime import datetime, timedelta
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    filters, ContextTypes
)

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────

TELEGRAM_TOKEN    = "7805204483:AAFMe8PqaV6Yz4PKeMZ3La4Nyg4Wkv-9GLw"
ANTHROPIC_API_KEY = "TU_API_KEY_AQUI"  # Reemplazá con tu API key
TIMEZONE          = pytz.timezone("America/Argentina/Buenos_Aires")
DATA_FILE         = "reminders.json"

# ─────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
log = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# PERSISTENCIA — guardar recordatorios en JSON
# ─────────────────────────────────────────────

def load_reminders() -> list:
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return []
    return []

def save_reminders(reminders: list):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(reminders, f, ensure_ascii=False, indent=2)

# ─────────────────────────────────────────────
# IA — Interpretar mensaje con Claude
# ─────────────────────────────────────────────

def interpret_message(text: str) -> dict:
    """Usa Claude para interpretar el mensaje y extraer la acción."""
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    now = datetime.now(TIMEZONE)
    now_str = now.strftime("%Y-%m-%d %H:%M")
    day_name = now.strftime("%A")

    prompt = f"""Sos un asistente de recordatorios. La fecha y hora actual es: {now_str} ({day_name}, hora Argentina).

El usuario escribió: "{text}"

Analizá el mensaje y respondé SOLO con un JSON válido con esta estructura:

Para crear un recordatorio único:
{{"accion": "crear_unico", "texto": "qué recordar", "datetime": "YYYY-MM-DD HH:MM"}}

Para crear un recordatorio recurrente:
{{"accion": "crear_recurrente", "texto": "qué recordar", "frecuencia": "diario|semanal|mensual", "hora": "HH:MM", "dia_semana": "lunes|martes|...|domingo (solo si es semanal)", "dia_mes": 1 (solo si es mensual)}}

Para listar recordatorios:
{{"accion": "listar"}}

Para cancelar un recordatorio:
{{"accion": "cancelar", "texto": "texto aproximado del recordatorio a cancelar"}}

Para una consulta que no es un recordatorio:
{{"accion": "desconocido", "respuesta": "respuesta amigable en español"}}

Reglas:
- Si el usuario dice "mañana", calculá la fecha correcta basándote en {now_str}
- Si dice "en X horas/minutos", calculá la hora exacta
- Si dice "todos los días", es recurrente diario
- Si dice "todos los lunes/martes/etc", es recurrente semanal
- Solo respondé con el JSON, sin texto adicional ni backticks"""

    try:
        message = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=300,
            messages=[{"role": "user", "content": prompt}]
        )
        response = message.content[0].text.strip()
        # Limpiar posibles backticks
        response = response.replace("```json", "").replace("```", "").strip()
        return json.loads(response)
    except Exception as e:
        log.error(f"Error interpretando mensaje: {e}")
        return {"accion": "desconocido", "respuesta": "No entendí bien, ¿podés reformularlo?"}

# ─────────────────────────────────────────────
# HANDLERS DE TELEGRAM
# ─────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 ¡Hola! Soy tu bot de recordatorios.\n\n"
        "Podés decirme cosas como:\n"
        "• <i>Recordame comprar pan mañana a las 9am</i>\n"
        "• <i>Recordame tomar agua todos los días a las 8am</i>\n"
        "• <i>Recordame llamar a mamá todos los lunes a las 6pm</i>\n"
        "• <i>Qué tengo pendiente?</i>\n"
        "• <i>Cancelá el recordatorio de comprar pan</i>\n\n"
        "¡Escribime lo que necesitás! 🗓️",
        parse_mode="HTML"
    )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    chat_id = str(update.effective_chat.id)
    log.info(f"Mensaje recibido: {text}")

    # Interpretar con IA
    result = interpret_message(text)
    accion = result.get("accion")

    reminders = load_reminders()

    if accion == "crear_unico":
        reminder = {
            "id": int(datetime.now().timestamp()),
            "tipo": "unico",
            "texto": result["texto"],
            "datetime": result["datetime"],
            "chat_id": chat_id,
            "enviado": False
        }
        reminders.append(reminder)
        save_reminders(reminders)

        # Formatear fecha para mostrar
        dt = datetime.strptime(result["datetime"], "%Y-%m-%d %H:%M")
        dt_str = dt.strftime("%d/%m/%Y a las %H:%M")

        await update.message.reply_text(
            f"✅ Recordatorio creado!\n\n"
            f"📝 <b>{result['texto']}</b>\n"
            f"🕐 {dt_str}",
            parse_mode="HTML"
        )

    elif accion == "crear_recurrente":
        frecuencia = result.get("frecuencia", "diario")
        hora = result.get("hora", "09:00")
        dia_semana = result.get("dia_semana", "")
        dia_mes = result.get("dia_mes", 1)

        reminder = {
            "id": int(datetime.now().timestamp()),
            "tipo": "recurrente",
            "texto": result["texto"],
            "frecuencia": frecuencia,
            "hora": hora,
            "dia_semana": dia_semana,
            "dia_mes": dia_mes,
            "chat_id": chat_id,
        }
        reminders.append(reminder)
        save_reminders(reminders)

        if frecuencia == "diario":
            freq_str = f"todos los días a las {hora}"
        elif frecuencia == "semanal":
            freq_str = f"todos los {dia_semana} a las {hora}"
        else:
            freq_str = f"el día {dia_mes} de cada mes a las {hora}"

        await update.message.reply_text(
            f"✅ Recordatorio recurrente creado!\n\n"
            f"📝 <b>{result['texto']}</b>\n"
            f"🔁 {freq_str}",
            parse_mode="HTML"
        )

    elif accion == "listar":
        activos = [r for r in reminders if r.get("chat_id") == chat_id and not r.get("enviado", False)]

        if not activos:
            await update.message.reply_text("📭 No tenés recordatorios activos.")
            return

        msg = "📋 <b>Tus recordatorios:</b>\n\n"
        for r in activos:
            if r["tipo"] == "unico":
                dt = datetime.strptime(r["datetime"], "%Y-%m-%d %H:%M")
                msg += f"• {r['texto']} — {dt.strftime('%d/%m a las %H:%M')}\n"
            else:
                if r["frecuencia"] == "diario":
                    msg += f"• {r['texto']} — todos los días a las {r['hora']}\n"
                elif r["frecuencia"] == "semanal":
                    msg += f"• {r['texto']} — todos los {r['dia_semana']} a las {r['hora']}\n"
                else:
                    msg += f"• {r['texto']} — día {r['dia_mes']} de cada mes a las {r['hora']}\n"

        await update.message.reply_text(msg, parse_mode="HTML")

    elif accion == "cancelar":
        texto_buscar = result.get("texto", "").lower()
        antes = len(reminders)
        reminders = [
            r for r in reminders
            if not (r.get("chat_id") == chat_id and texto_buscar in r["texto"].lower())
        ]
        save_reminders(reminders)

        if len(reminders) < antes:
            await update.message.reply_text(f"🗑️ Recordatorio cancelado.")
        else:
            await update.message.reply_text(f"❓ No encontré ese recordatorio. Escribí <i>qué tengo pendiente</i> para ver la lista.", parse_mode="HTML")

    else:
        respuesta = result.get("respuesta", "No entendí. Podés pedirme que te recuerde algo o preguntarme qué tenés pendiente.")
        await update.message.reply_text(respuesta)

# ─────────────────────────────────────────────
# CHEQUEAR Y ENVIAR RECORDATORIOS PENDIENTES
# ─────────────────────────────────────────────

async def check_reminders(context: ContextTypes.DEFAULT_TYPE):
    """Corre cada minuto y envía recordatorios que correspondan."""
    now = datetime.now(TIMEZONE)
    now_str = now.strftime("%Y-%m-%d %H:%M")
    reminders = load_reminders()
    modified = False

    for r in reminders:
        try:
            if r["tipo"] == "unico" and not r.get("enviado", False):
                if r["datetime"] == now_str:
                    await context.bot.send_message(
                        chat_id=r["chat_id"],
                        text=f"🔔 <b>Recordatorio:</b> {r['texto']}",
                        parse_mode="HTML"
                    )
                    r["enviado"] = True
                    modified = True
                    log.info(f"Recordatorio único enviado: {r['texto']}")

            elif r["tipo"] == "recurrente":
                hora_ahora = now.strftime("%H:%M")
                if r["hora"] != hora_ahora:
                    continue

                enviar = False
                if r["frecuencia"] == "diario":
                    enviar = True
                elif r["frecuencia"] == "semanal":
                    dias = {"lunes": 0, "martes": 1, "miércoles": 2, "jueves": 3,
                            "viernes": 4, "sábado": 5, "domingo": 6}
                    if dias.get(r.get("dia_semana", "")) == now.weekday():
                        enviar = True
                elif r["frecuencia"] == "mensual":
                    if r.get("dia_mes") == now.day:
                        enviar = True

                if enviar:
                    await context.bot.send_message(
                        chat_id=r["chat_id"],
                        text=f"🔔 <b>Recordatorio:</b> {r['texto']}",
                        parse_mode="HTML"
                    )
                    log.info(f"Recordatorio recurrente enviado: {r['texto']}")

        except Exception as e:
            log.error(f"Error enviando recordatorio: {e}")

    if modified:
        save_reminders(reminders)

# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    log.info("Bot de recordatorios iniciado")

    app = Application.builder().token(TELEGRAM_TOKEN).build()

    # Handlers
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # Job que chequea recordatorios cada minuto
    app.job_queue.run_repeating(check_reminders, interval=60, first=10)

    log.info("Escuchando mensajes...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
