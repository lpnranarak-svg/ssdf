import discord
from discord.ext import commands
from discord.ui import View, Button, Select, Modal, TextInput
from discord import app_commands
import json
import os
from datetime import datetime

# ------------------------
# KONFIGURACJA
# ------------------------
TOKEN = "MTQwNzEzOTA0MTQ3NTk1MjY2MA.GDA1yl.YJN3sGUF23YgT6UiJaOAh9N0zjuqqqkkFCOOBI"  # <- Twój token bota
ROLE_SELLER_ID = 1407117234249404486  # <- ID roli @sprzedawca

# ------------------------
# Obsługa JSON
# ------------------------
DATA_FILE = "data.json"

if os.path.exists(DATA_FILE):
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        DATA = json.load(f)
else:
    DATA = {"products": [], "tickets": []}

PRODUCTS = DATA.get("products", [])


def save_data():
    DATA["products"] = PRODUCTS
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(DATA, f, ensure_ascii=False, indent=4)


def log_ticket(user_id, product=None, ticket_type="ticket"):
    log = {
        "user_id": user_id,
        "product": product,
        "ticket_type": ticket_type,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    DATA.setdefault("tickets", []).append(log)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(DATA, f, ensure_ascii=False, indent=4)


# ------------------------
# BOT
# ------------------------
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="/", intents=intents)


# ------------------------
# Widoki
# ------------------------
class BuyButton(Button):
    def __init__(self):
        super().__init__(label="🛒 Otwórz sklep", style=discord.ButtonStyle.green, custom_id="buy_button")

    async def callback(self, interaction: discord.Interaction):
        if not PRODUCTS:
            await interaction.response.send_message("❌ Brak dostępnych produktów.", ephemeral=True)
        else:
            embed = discord.Embed(
                title="🛒 Sklep serwera",
                description="Wybierz produkt z listy poniżej, aby złożyć zamówienie.",
                color=discord.Color.green()
            )
            if interaction.guild.icon:
                embed.set_thumbnail(url=interaction.guild.icon.url)
            embed.set_footer(text="Kliknij aby złożyć zamówienie ✨")
            await interaction.response.send_message(embed=embed, view=ShopView(), ephemeral=True)


class TicketView(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(Button(label="🎫 Otwórz ticket", style=discord.ButtonStyle.primary, custom_id="open_ticket"))


class ProductSelect(Select):
    def __init__(self):
        options = [discord.SelectOption(label=f"{name} - {price}zł", description=desc, emoji="📦") for name, desc, price in PRODUCTS]
        super().__init__(placeholder="📋 Wybierz produkt...", options=options, custom_id="select_product")

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        selected_option = self.values[0]
        product = selected_option.split(" - ")[0]

        # Sprawdź duplikaty
        for channel in guild.text_channels:
            if channel.name.startswith("zamowienie-") and interaction.user.name in channel.name:
                await interaction.response.send_message("❌ Masz już otwarte zamówienie!", ephemeral=True)
                return

        # Uprawnienia
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True)
        }
        seller_role = guild.get_role(ROLE_SELLER_ID)
        if seller_role:
            overwrites[seller_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True)

        # Tworzymy kanał
        channel = await guild.create_text_channel(
            name=f"zamowienie-{interaction.user.name}", overwrites=overwrites
        )

        embed = discord.Embed(
            title="🛒 Nowe Zamówienie",
            description=f"{interaction.user.mention} zamówił: **{product}**. Opisz szczegóły zamówienia.\n\n<@&{ROLE_SELLER_ID}> wkrótce się z Tobą skontaktuje.",
            color=discord.Color.green()
        )
        embed.set_footer(text="Czekaj na potwierdzenie sprzedawcy")
        await channel.send(embed=embed)
        await interaction.response.send_message(f"✅ Ticket dla zamówienia {product} utworzony: {channel.mention}", ephemeral=True)

        log_ticket(interaction.user.id, product, ticket_type="order")


class ShopView(View):
    def __init__(self):
        super().__init__(timeout=60)
        if PRODUCTS:
            self.add_item(ProductSelect())


class BuyView(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(BuyButton())


# ------------------------
# Modal opinii
# ------------------------
class OpinionModal(Modal, title="💬 Dodaj opinię"):
    rating = TextInput(label="Ilość gwiazdek (1-5)", placeholder="np. 5", max_length=1)
    description = TextInput(label="Opinia", style=discord.TextStyle.paragraph, placeholder="Napisz swoją opinię...", max_length=500)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            stars = int(self.rating.value)
            if stars < 1 or stars > 5:
                raise ValueError
        except ValueError:
            await interaction.response.send_message("❌ Podaj poprawną liczbę gwiazdek (1-5).", ephemeral=True)
            return

        star_emojis = "⭐" * stars + "☆" * (5 - stars)
        embed = discord.Embed(
            title=f"💬 Opinia od {interaction.user.display_name}",
            description=self.description.value,
            color=discord.Color.blurple()
        )
        embed.add_field(name="Ocena", value=star_emojis, inline=False)
        embed.set_footer(text="Dziękujemy za Twoją opinię!")

        channel = discord.utils.get(interaction.guild.channels, name="💬-opinie")
        if channel:
            await channel.send(embed=embed)
        await interaction.response.send_message("✅ Twoja opinia została dodana!", ephemeral=True)


# ------------------------
# Eventy i logika
# ------------------------
@bot.event
async def on_ready():
    print(f"✅ Zalogowano jako {bot.user}")
    bot.add_view(TicketView())
    bot.add_view(BuyView())
    await bot.tree.sync()


def generuj_liste_produktow():
    if not PRODUCTS:
        return "Brak dostępnych produktów. Użyj /dodajprodukt aby dodać nowy."
    tekst = "\n".join([f"📦 **{name}** ({price}zł)\n{desc}" for name, desc, price in PRODUCTS])
    return f"**Dostępne produkty:**\n{tekst}"


@bot.event
async def on_interaction(interaction: discord.Interaction):
    if interaction.data and interaction.data.get("custom_id") == "open_ticket":
        guild = interaction.guild
        # Sprawdź duplikaty
        for channel in guild.text_channels:
            if channel.name.startswith("ticket-") and interaction.user.name in channel.name:
                await interaction.response.send_message("❌ Masz już otwarty ticket!", ephemeral=True)
                return

        # Uprawnienia
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True)
        }
        seller_role = guild.get_role(ROLE_SELLER_ID)
        if seller_role:
            overwrites[seller_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True)

        channel = await guild.create_text_channel(
            name=f"ticket-{interaction.user.name}", overwrites=overwrites
        )
        embed = discord.Embed(
            title="🎫 Nowy Ticket",
            description=f"Ticket dla {interaction.user.mention}! Opisz swój problem lub zamówienie.\n\n<@&{ROLE_SELLER_ID}> wkrótce się z Tobą skontaktuje.",
            color=discord.Color.blue()
        )
        embed.set_footer(text="Nasz zespół wkrótce się odezwie")
        await channel.send(embed=embed)
        await interaction.response.send_message(f"Ticket utworzony: {channel.mention}", ephemeral=True)

        log_ticket(interaction.user.id, ticket_type="support")


# ------------------------
# Slash Commandy (app_commands)
# ------------------------
@bot.tree.command(name="setup", description="Automatyczna konfiguracja bota (kanały, sklep, opinie)")
@app_commands.checks.has_permissions(administrator=True)
async def setup(interaction: discord.Interaction):
    guild = interaction.guild
    existing_channels = {ch.name: ch for ch in guild.channels}

    if "💬-opinie" not in existing_channels:
        opinie_channel = await guild.create_text_channel("💬-opinie")
        await opinie_channel.send(embed=discord.Embed(
            title="💬 Opinie",
            description="⭐ Zostaw swoją opinię o serwerze i sklepie! Każda opinia jest cenna.",
            color=discord.Color.blurple()
        ).set_footer(text="Twoja opinia się liczy!"))

    if "🛒-zamowienia" not in existing_channels:
        zamowienia_channel = await guild.create_text_channel("🛒-zamowienia")
        await zamowienia_channel.send(embed=discord.Embed(
            title="🛒 Zamówienia",
            description=generuj_liste_produktow(),
            color=discord.Color.orange()
        ).set_footer(text="Bezpieczne zakupy na naszym serwerze 🛡️"), view=BuyView())

    if "📜-logi-zakupow" not in existing_channels:
        await guild.create_text_channel("📜-logi-zakupow")

    await interaction.response.send_message("✅ Setup zakończony! Kanały zostały utworzone.", ephemeral=True)


@bot.tree.command(name="opinia", description="Dodaj swoją opinię o serwerze i sklepie")
async def opinia(interaction: discord.Interaction):
    await interaction.response.send_modal(OpinionModal())


@bot.tree.command(name="potwierdz", description="Potwierdź zakup użytkownika")
@app_commands.checks.has_permissions(administrator=True)
async def potwierdz(interaction: discord.Interaction, user: discord.Member):
    embed = discord.Embed(
        title="✅ Zakup potwierdzony",
        description=f"Zakup użytkownika {user.mention} został potwierdzony przez {interaction.user.mention}.",
        color=discord.Color.green()
    )
    embed.set_footer(text="Dziękujemy za zakup! 🛒")
    await interaction.response.send_message(embed=embed)

    guild = interaction.guild
    log_channel = discord.utils.get(guild.channels, name="📜-logi-zakupow")
    if log_channel:
        log_embed = discord.Embed(
            title="📜 Log Zakupu",
            description=f"{user.mention} dokonał zakupu, potwierdzone przez {interaction.user.mention}.",
            color=discord.Color.gold()
        )
        log_embed.set_footer(text="Automatyczny zapis transakcji")
        await log_channel.send(embed=log_embed)

    log_ticket(user.id, ticket_type="confirmed_purchase")

    for channel in guild.text_channels:
        if channel.name.startswith("zamowienie-") and user.name in channel.name:
            close_embed = discord.Embed(
                title="🔒 Ticket zamknięty",
                description=f"Zakup {user.mention} został potwierdzony, ticket zostaje zamknięty.",
                color=discord.Color.red()
            )
            await channel.send(embed=close_embed)
            await channel.delete()


# ------------------------
# Dodawanie produktu
# ------------------------
@bot.tree.command(name="dodajprodukt", description="Dodaj produkt do sklepu")
async def dodajprodukt(interaction: discord.Interaction, nazwa: str, opis: str, cena: int):
    if not (interaction.user.guild_permissions.administrator or interaction.user.get_role(ROLE_SELLER_ID)):
        await interaction.response.send_message("❌ Nie masz uprawnień do dodawania produktów.", ephemeral=True)
        return

    PRODUCTS.append((nazwa, opis, cena))
    save_data()

    guild = interaction.guild
    channel = discord.utils.get(guild.channels, name="🛒-zamowienia")
    if channel:
        async for msg in channel.history(limit=10):
            if msg.author == bot.user and msg.embeds:
                embed = discord.Embed(
                    title="🛒 Zamówienia",
                    description=generuj_liste_produktow(),
                    color=discord.Color.orange()
                ).set_footer(text="Bezpieczne zakupy na naszym serwerze 🛡️")
                await msg.edit(embed=embed, view=BuyView())
                break

    await interaction.response.send_message(f"✅ Dodano produkt: **{nazwa}** ({cena}zł) - {opis}", ephemeral=True)


# ------------------------
# START BOTA
# ------------------------
bot.run(TOKEN)