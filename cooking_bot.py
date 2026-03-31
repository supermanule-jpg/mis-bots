"""
Chef Personal Bot - Telegram
==============================
Bot de cocina completo con:
- Inventario de ingredientes persistente
- Reconocimiento de ingredientes por foto (Claude Vision)
- Carga por notas de voz
- Alertas de vencimiento
- Receta diaria automática a las 11am
- Modo Salvavidas (/salvavidas)
- Modo Alta Paja (/paja)
- Lista del súper (/lista)
- Menú semanal (/menu)
- Botón "¡Cocinado!" para descontar ingredientes

SETUP EN REPLIT:
1. Subir como main.py
2. requirements.txt: python-telegram-bot[job-queue] anthropic pytz
3. Reemplazá TU_API_KEY_AQUI con tu API key
4. Correr
"""

import logging
import json
import os
import base64
import re
import anthropic
import pytz
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, filters, ContextTypes
)

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────

TELEGRAM_TOKEN    = "8737433492:AAFaZL5sP3BGhyRJ6ZrKl05Y_DIYIRHsQO8"
ANTHROPIC_API_KEY = "TU_API_KEY_AQUI"
CHAT_ID           = "6359768738"

TIMEZONE = pytz.timezone("America/Argentina/Buenos_Aires")

PERFIL = {
    "personas": 2,
    "cocinas": "argentina/latina, italiana, rápida (menos de 30 minutos)",
}

INVENTARIO_FILE = "inventario.json"
HISTORIAL_FILE  = "historial_recetas.json"
COMIDAS_FILE    = "comidas_semana.json"
LISTA_FILE      = "lista_compras.json"
LISTA_FILE      = "lista_compras.json"

# ─────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
log = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# PERSISTENCIA
# ─────────────────────────────────────────────

def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            pass
    return default

def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def load_lista():
    return load_json(LISTA_FILE, [])

def save_lista(l):
    save_json(LISTA_FILE, l)

def load_lista():
    return load_json(LISTA_FILE, [])

def save_lista(l):
    save_json(LISTA_FILE, l)

def load_inventario():
    return load_json(INVENTARIO_FILE, [])

def save_inventario(inv):
    save_json(INVENTARIO_FILE, inv)

def load_historial():
    return load_json(HISTORIAL_FILE, [])

def save_historial(h):
    save_json(HISTORIAL_FILE, h)

def load_comidas():
    return load_json(COMIDAS_FILE, [])

def save_comidas(c):
    save_json(COMIDAS_FILE, c)

# ─────────────────────────────────────────────
# CLAUDE
# ─────────────────────────────────────────────

def ask_claude(prompt, max_tokens=1000):
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    try:
        msg = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}]
        )
        return msg.content[0].text.strip()
    except Exception as e:
        log.error(f"Error Claude: {e}")
        return "Error generando respuesta."

def ask_claude_vision(prompt, image_base64, media_type="image/jpeg"):
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    try:
        msg = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=500,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": image_base64}},
                    {"type": "text", "text": prompt}
                ]
            }]
        )
        return msg.content[0].text.strip()
    except Exception as e:
        log.error(f"Error Claude Vision: {e}")
        return "No pude analizar la imagen."

# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def inventario_texto(inventario):
    if not inventario:
        return "El inventario está vacío."
    hoy = datetime.now(TIMEZONE).date()
    lines = []
    for item in inventario:
        nombre   = item.get("nombre", "")
        cantidad = item.get("cantidad", "")
        vence    = item.get("vence", "")
        alerta   = ""
        if vence:
            try:
                fecha_vence = datetime.strptime(vence, "%Y-%m-%d").date()
                dias = (fecha_vence - hoy).days
                if dias <= 0:
                    alerta = " ⚠️ VENCIDO"
                elif dias <= 2:
                    alerta = f" ⚠️ vence en {dias}d"
            except:
                pass
        lines.append(f"• {nombre} {cantidad}{alerta}")
    return "\n".join(lines)

def ing_para_claude(inventario):
    if not inventario:
        return "ninguno"
    return ", ".join([f"{i['nombre']} ({i['cantidad']})" for i in inventario])

def generar_receta(ingredientes=None, modo="normal", historial=None):
    hist_str = ", ".join((historial or [])[-10:]) or "ninguna"

    if modo == "paja":
        modo_texto = "ULTRA RÁPIDA: máximo 15 minutos, una sola sartén o microondas, mínimo esfuerzo"
    elif modo == "salvavidas":
        modo_texto = "usar ingredientes raros o sueltos, ser creativo con combinaciones inusuales"
    else:
        modo_texto = f"estilo {PERFIL['cocinas']}, menos de 30 minutos"

    ing_texto = f"Ingredientes disponibles: {ingredientes}" if ingredientes else "Ingredientes comunes de cocina"

    prompt = (
        f"Sos un chef argentino. Generá una receta:\n"
        f"- {ing_texto}\n"
        f"- Para {PERFIL['personas']} personas\n"
        f"- Modo: {modo_texto}\n"
        f"- No repetir: {hist_str}\n\n"
        f"Formato (sin asteriscos):\n"
        f"🍽️ NOMBRE\n\n"
        f"⏱️ Tiempo: X minutos\n"
        f"👥 Porciones: {PERFIL['personas']}\n\n"
        f"🛒 INGREDIENTES:\n"
        f"- ingrediente 1\n\n"
        f"👨‍🍳 PREPARACIÓN:\n"
        f"1. paso\n\n"
        f"💡 TIP: consejo"
    )
    return ask_claude(prompt, max_tokens=700)

# ─────────────────────────────────────────────
# COMANDOS
# ─────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👨‍🍳 <b>¡Hola! Soy tu chef personal!</b>\n\n"
        "<b>Comandos:</b>\n"
        "/receta — receta al instante\n"
        "/salvavidas — receta con lo que sobre\n"
        "/paja — receta en 15 min, una sartén\n"
        "/inventario — ver qué tenés\n"
        "/lista — lista del súper\n"
        "/menu — menú para la semana\n\n"
        "<b>También podés:</b>\n"
        "📸 Foto de la heladera → anoto los ingredientes\n"
        "🎙️ Audio diciendo qué tenés\n"
        "💬 <i>Tengo pollo y papa, ¿qué hago?</i>\n"
        "✍️ <i>Agregá 500g de carne (vence en 2 días)</i>",
        parse_mode="HTML"
    )

async def cmd_receta(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("👨‍🍳 Generando receta...")
    inv = load_inventario()
    hist = load_historial()
    receta = generar_receta(ing_para_claude(inv), "normal", hist)
    nombre = receta.split("\n")[0].replace("🍽️", "").strip()
    hist.append(nombre)
    save_historial(hist)
    comidas = load_comidas()
    comidas.append({"fecha": datetime.now(TIMEZONE).strftime("%Y-%m-%d"), "receta": nombre})
    save_comidas(comidas)
    kb = [[InlineKeyboardButton("✅ ¡Cocinado!", callback_data=f"cocinado:{nombre}")]]
    await update.message.reply_text(receta, reply_markup=InlineKeyboardMarkup(kb))

async def cmd_salvavidas(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🆘 Modo Salvavidas...")
    inv = load_inventario()
    hist = load_historial()
    receta = generar_receta(ing_para_claude(inv), "salvavidas", hist)
    nombre = receta.split("\n")[0].replace("🍽️", "").strip()
    hist.append(nombre)
    save_historial(hist)
    kb = [[InlineKeyboardButton("✅ ¡Cocinado!", callback_data=f"cocinado:{nombre}")]]
    await update.message.reply_text(receta, reply_markup=InlineKeyboardMarkup(kb))

async def cmd_paja(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("😴 Modo Alta Paja...")
    inv = load_inventario()
    hist = load_historial()
    receta = generar_receta(ing_para_claude(inv), "paja", hist)
    nombre = receta.split("\n")[0].replace("🍽️", "").strip()
    hist.append(nombre)
    save_historial(hist)
    kb = [[InlineKeyboardButton("✅ ¡Cocinado!", callback_data=f"cocinado:{nombre}")]]
    await update.message.reply_text(receta, reply_markup=InlineKeyboardMarkup(kb))

async def cmd_inventario(update: Update, context: ContextTypes.DEFAULT_TYPE):
    inv = load_inventario()
    await update.message.reply_text(
        f"🧺 <b>Tu inventario:</b>\n\n{inventario_texto(inv)}\n\n"
        f"Para agregar: <i>agregá 500g de pollo (vence en 2 días)</i>\n"
        f"Para sacar: <i>sacá la leche</i>",
        parse_mode="HTML"
    )

async def cmd_lista(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lista_manual = load_lista()
    pendientes = [i for i in lista_manual if not i.get("comprado")]
    comprados  = [i for i in lista_manual if i.get("comprado")]

    # Parte manual
    msg = "🛒 <b>Lista del súper:</b>\n\n"
    if pendientes:
        msg += "<b>📝 Tu lista:</b>\n"
        for i, item in enumerate(pendientes):
            msg += f"{i+1}. {item['nombre']}\n"
        msg += "\n"
    if comprados:
        msg += "<b>✅ Comprado:</b>\n"
        for item in comprados:
            msg += f"• ~~{item['nombre']}~~\n"
        msg += "\n"

    if not pendientes and not comprados:
        msg += "Tu lista está vacía.\n\n"

    msg += "💡 <i>Decime 'agregá a la lista detergente' o 'tachá el jabón'</i>\n\n"

    # Sugerencias de IA
    await update.message.reply_text(msg + "⏳ Generando sugerencias de IA...", parse_mode="HTML")

    inv = load_inventario()
    comidas = load_comidas()
    hoy = datetime.now(TIMEZONE).date()
    recientes = [c["receta"] for c in comidas
                 if (hoy - datetime.strptime(c["fecha"], "%Y-%m-%d").date()).days <= 7]
    prompt = (
        f"Inventario actual: {ing_para_claude(inv)}\n"
        f"Cocinado esta semana: {', '.join(recientes) or 'nada'}\n"
        f"Sugerí qué comprar para la próxima semana para {PERFIL['personas']} personas.\n"
        f"Cocina {PERFIL['cocinas']}.\n"
        f"Formato: viñetas agrupadas por sección (verduras, carnes, lácteos, etc). Sin asteriscos."
    )
    sugerencias = ask_claude(prompt, max_tokens=500)
    await update.message.reply_text(f"🤖 <b>Sugerencias de IA:</b>\n\n{sugerencias}", parse_mode="HTML")

async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("📅 Generando menú semanal...")
    inv = load_inventario()
    hist = load_historial()
    prompt = (
        f"Generá menú para 5 días para {PERFIL['personas']} personas.\n"
        f"Ingredientes disponibles: {ing_para_claude(inv)}\n"
        f"No repetir: {', '.join(hist[-10:]) or 'ninguna'}\n"
        f"Cocina {PERFIL['cocinas']}.\n"
        f"Para cada día: nombre del plato, tiempo, ingredientes principales.\n"
        f"Al final: qué hay que comprar. Sin asteriscos."
    )
    menu = ask_claude(prompt, max_tokens=900)
    await update.message.reply_text(f"📅 <b>Menú de la semana:</b>\n\n{menu}", parse_mode="HTML")

# ─────────────────────────────────────────────
# MENSAJES
# ─────────────────────────────────────────────

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("📸 Analizando la foto...")
    photo = update.message.photo[-1]
    file = await context.bot.get_file(photo.file_id)
    file_bytes = await file.download_as_bytearray()
    img_b64 = base64.b64encode(file_bytes).decode("utf-8")

    prompt = (
        "Analizá esta imagen de heladera o alimentos. "
        "Listá todos los ingredientes que ves con cantidad aproximada. "
        "Formato exacto:\n- Nombre (cantidad)\nUn ingrediente por línea. Solo lo que ves claramente."
    )
    resultado = ask_claude_vision(prompt, img_b64)

    inv = load_inventario()
    lineas = [l.strip("- ").strip() for l in resultado.split("\n") if l.strip().startswith("-")]
    nuevos = 0
    for linea in lineas:
        if not linea:
            continue
        partes = linea.split("(")
        nombre = partes[0].strip()
        cantidad = partes[1].strip(")").strip() if len(partes) > 1 else ""
        if not any(i["nombre"].lower() == nombre.lower() for i in inv):
            inv.append({"nombre": nombre, "cantidad": cantidad, "vence": "",
                       "agregado": datetime.now(TIMEZONE).strftime("%Y-%m-%d")})
            nuevos += 1
    save_inventario(inv)

    await update.message.reply_text(
        f"✅ <b>Ingredientes detectados:</b>\n\n{resultado}\n\n"
        f"📦 {nuevos} ingredientes nuevos agregados al inventario.",
        parse_mode="HTML"
    )

async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎙️ Recibí tu audio! Escribime lo que dijiste y lo anoto:\n\n"
        "Ejemplo: <i>Agregá 500g de carne picada y sacá la leche</i>",
        parse_mode="HTML"
    )

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    texto = update.message.text
    texto_lower = texto.lower()
    inv = load_inventario()

    # Agregar ingredientes
    if any(p in texto_lower for p in ["agregá", "agrega", "añadí", "compré", "conseguí"]):
        prompt = (
            f"El usuario dice: '{texto}'\n"
            f"Extraé ingredientes a AGREGAR. Respondé SOLO con JSON válido:\n"
            f'[{{"nombre": "X", "cantidad": "Y", "vence_dias": N_o_null}}]\n'
            f"Si no hay nada: []"
        )
        resultado = ask_claude(prompt, max_tokens=300)
        try:
            match = re.search(r'\[.*\]', resultado, re.DOTALL)
            if match:
                nuevos = json.loads(match.group())
                for item in nuevos:
                    nombre = item.get("nombre", "")
                    if not nombre:
                        continue
                    vence_dias = item.get("vence_dias")
                    vence_str = ""
                    if vence_dias:
                        vence_str = (datetime.now(TIMEZONE).date() + timedelta(days=int(vence_dias))).strftime("%Y-%m-%d")
                    existe = False
                    for i in inv:
                        if i["nombre"].lower() == nombre.lower():
                            i["cantidad"] = item.get("cantidad", i["cantidad"])
                            if vence_str:
                                i["vence"] = vence_str
                            existe = True
                            break
                    if not existe:
                        inv.append({"nombre": nombre, "cantidad": item.get("cantidad", ""),
                                   "vence": vence_str, "agregado": datetime.now(TIMEZONE).strftime("%Y-%m-%d")})
                save_inventario(inv)
                nombres = [i.get("nombre") for i in nuevos if i.get("nombre")]
                if nombres:
                    await update.message.reply_text(f"✅ Agregado: {', '.join(nombres)}")
                    return
        except:
            pass

    # Agregar a lista de compras manual
    if "a la lista" in texto_lower or ("lista" in texto_lower and any(p in texto_lower for p in ["agregá", "agrega", "añadí", "poné", "pon"])):
        prompt = (
            f"El usuario dice: '{texto}'\n"
            f"Extraé items a agregar a la lista de compras. Respondé SOLO con JSON:\n"
            f'[{{"nombre": "item1"}}, {{"nombre": "item2"}}]\n'
            f"Si no hay nada: []"
        )
        resultado = ask_claude(prompt, max_tokens=200)
        try:
            match = re.search(r'\[.*\]', resultado, re.DOTALL)
            if match:
                nuevos = json.loads(match.group())
                lista = load_lista()
                nombres = []
                for item in nuevos:
                    nombre = item.get("nombre", "")
                    if nombre and not any(i["nombre"].lower() == nombre.lower() for i in lista):
                        lista.append({"nombre": nombre, "comprado": False})
                        nombres.append(nombre)
                save_lista(lista)
                if nombres:
                    await update.message.reply_text(f"✅ Agregado a la lista: {', '.join(nombres)}")
                    return
        except:
            pass

    # Tachar de lista de compras
    elif any(p in texto_lower for p in ["tachá", "tacha", "compré", "ya compré"]) and "lista" not in texto_lower:
        prompt = (
            f"El usuario dice: '{texto}'\n"
            f"Extraé items comprados/tachados. Respondé SOLO con JSON: [\"item1\", \"item2\"]\n"
            f"Si no hay nada: []"
        )
        resultado = ask_claude(prompt, max_tokens=200)
        try:
            match = re.search(r'\[.*\]', resultado, re.DOTALL)
            if match:
                tachados = json.loads(match.group())
                lista = load_lista()
                tachados_ok = []
                for item in lista:
                    if any(t.lower() in item["nombre"].lower() for t in tachados):
                        item["comprado"] = True
                        tachados_ok.append(item["nombre"])
                        # También agregar al inventario
                        inv = load_inventario()
                        if not any(i["nombre"].lower() == item["nombre"].lower() for i in inv):
                            inv.append({"nombre": item["nombre"], "cantidad": "", "vence": "",
                                       "agregado": datetime.now(TIMEZONE).strftime("%Y-%m-%d")})
                            save_inventario(inv)
                save_lista(lista)
                if tachados_ok:
                    await update.message.reply_text(f"✅ Comprado y agregado al inventario: {', '.join(tachados_ok)}")
                    return
        except:
            pass

    # Sacar ingredientes
    elif any(p in texto_lower for p in ["sacá", "saca", "se terminó", "se acabó", "ya no tengo", "usé"]):
        prompt = (
            f"El usuario dice: '{texto}'\n"
            f"Extraé ingredientes a ELIMINAR. Respondé SOLO con JSON: [\"nombre1\", \"nombre2\"]\n"
            f"Si no hay nada: []"
        )
        resultado = ask_claude(prompt, max_tokens=200)
        try:
            match = re.search(r'\[.*\]', resultado, re.DOTALL)
            if match:
                a_sacar = json.loads(match.group())
                inv = [i for i in inv if not any(s.lower() in i["nombre"].lower() for s in a_sacar)]
                save_inventario(inv)
                if a_sacar:
                    await update.message.reply_text(f"🗑️ Eliminado: {', '.join(a_sacar)}")
                    return
        except:
            pass

    # Sugerir receta con ingredientes mencionados
    elif any(p in texto_lower for p in ["qué hago", "que hago", "qué cocino", "que cocino", "receta con", "puedo hacer", "tengo"]):
        await update.message.reply_text("👨‍🍳 Buscando recetas...")
        hist = load_historial()
        receta = generar_receta(texto, "normal", hist)
        nombre = receta.split("\n")[0].replace("🍽️", "").strip()
        hist.append(nombre)
        save_historial(hist)
        kb = [[InlineKeyboardButton("✅ ¡Cocinado!", callback_data=f"cocinado:{nombre}")]]
        await update.message.reply_text(receta, reply_markup=InlineKeyboardMarkup(kb))
        return

    # Pregunta general
    else:
        await update.message.reply_text("👨‍🍳 Un momento...")
        prompt = (
            f"Sos un chef argentino simpático. El usuario pregunta:\n{texto}\n\n"
            f"Respondé claro, práctico y conciso. Máximo 200 palabras. Sin asteriscos."
        )
        await update.message.reply_text(ask_claude(prompt, max_tokens=400))

# ─────────────────────────────────────────────
# CALLBACK COCINADO
# ─────────────────────────────────────────────

async def handle_cocinado(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    receta_nombre = query.data.replace("cocinado:", "")
    inv = load_inventario()

    prompt = (
        f"El usuario cocinó: {receta_nombre}\n"
        f"Inventario: {ing_para_claude(inv)}\n"
        f"¿Qué ingredientes del inventario probablemente usó?\n"
        f"Respondé SOLO con JSON: [\"ingrediente1\", \"ingrediente2\"]"
    )
    resultado = ask_claude(prompt, max_tokens=200)

    try:
        match = re.search(r'\[.*\]', resultado, re.DOTALL)
        if match:
            usados = json.loads(match.group())
            inv = [i for i in inv if not any(u.lower() in i["nombre"].lower() for u in usados)]
            save_inventario(inv)
            await query.edit_message_reply_markup(reply_markup=None)
            await query.message.reply_text(
                f"✅ <b>¡Genial que cocinaste!</b>\n"
                f"Desconté: {', '.join(usados) if usados else 'nada identificado'}",
                parse_mode="HTML"
            )
    except:
        await query.message.reply_text("✅ ¡Genial que cocinaste!")

# ─────────────────────────────────────────────
# JOBS AUTOMÁTICOS
# ─────────────────────────────────────────────

async def send_daily_recipe(context: ContextTypes.DEFAULT_TYPE):
    inv = load_inventario()
    hist = load_historial()
    receta = generar_receta(ing_para_claude(inv), "normal", hist)
    nombre = receta.split("\n")[0].replace("🍽️", "").strip()
    hist.append(nombre)
    save_historial(hist)
    comidas = load_comidas()
    comidas.append({"fecha": datetime.now(TIMEZONE).strftime("%Y-%m-%d"), "receta": nombre})
    save_comidas(comidas)
    hoy = datetime.now(TIMEZONE).strftime("%A %d de %B")
    kb = [[InlineKeyboardButton("✅ ¡Cocinado!", callback_data=f"cocinado:{nombre}")]]
    await context.bot.send_message(
        chat_id=CHAT_ID,
        text=f"🌅 <b>Receta del día — {hoy}</b>\n\n{receta}",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(kb)
    )

async def check_vencimientos(context: ContextTypes.DEFAULT_TYPE):
    inv = load_inventario()
    hoy = datetime.now(TIMEZONE).date()
    alertas = []
    for item in inv:
        vence = item.get("vence", "")
        if not vence:
            continue
        try:
            dias = (datetime.strptime(vence, "%Y-%m-%d").date() - hoy).days
            if 0 <= dias <= 2:
                alertas.append((item["nombre"], dias))
        except:
            pass
    if alertas:
        msg = "⚠️ <b>Alerta de vencimientos:</b>\n\n"
        for nombre, dias in alertas:
            if dias == 0:
                msg += f"• {nombre} — ¡VENCE HOY!\n"
            elif dias == 1:
                msg += f"• {nombre} — vence mañana\n"
            else:
                msg += f"• {nombre} — vence en 2 días\n"
        msg += "\nEscribime /salvavidas para usar estos ingredientes hoy."
        await context.bot.send_message(chat_id=CHAT_ID, text=msg, parse_mode="HTML")

# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    log.info("Chef Personal Bot iniciado")
    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("receta", cmd_receta))
    app.add_handler(CommandHandler("salvavidas", cmd_salvavidas))
    app.add_handler(CommandHandler("paja", cmd_paja))
    app.add_handler(CommandHandler("inventario", cmd_inventario))
    app.add_handler(CommandHandler("lista", cmd_lista))
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(CallbackQueryHandler(handle_cocinado, pattern="^cocinado:"))

    # Receta diaria 11am (14:00 UTC)
    app.job_queue.run_daily(
        send_daily_recipe,
        time=datetime.strptime("14:00", "%H:%M").time().replace(tzinfo=pytz.UTC)
    )
    # Vencimientos 9am (12:00 UTC)
    app.job_queue.run_daily(
        check_vencimientos,
        time=datetime.strptime("12:00", "%H:%M").time().replace(tzinfo=pytz.UTC)
    )

    log.info("Escuchando mensajes...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
