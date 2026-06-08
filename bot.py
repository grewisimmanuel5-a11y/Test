import discord
from discord import ui, app_commands
from discord.ext import commands
import asyncio
import os
from datetime import datetime, timezone

# ================== KONFIGURATION ==================
TOKEN = 

OWNER_ID              = 1505950776772526309
STAFF_ROLE_ID         = 150595077672651984
HELPER_ROLE_ID        = 1505950776772526303
MANAGER_ROLE_ID       = 150595077677252630
ADMIN_ROLE_ID         = 1505950776772526306
MOD_ROLE_ID           = 1505950776772526305

TICKET_LOG_CHANNEL_ID   = 1505950779352285215
TICKET_PANEL_CHANNEL_ID = 1505950779352285215

# Ticket-Berechtigungen
TICKET_PERMISSIONS = {
    "support":  [HELPER_ROLE_ID, STAFF_ROLE_ID, MOD_ROLE_ID, MANAGER_ROLE_ID, ADMIN_ROLE_ID],
    "report":   [MOD_ROLE_ID, MANAGER_ROLE_ID, ADMIN_ROLE_ID],
    "entbann":  [MANAGER_ROLE_ID, ADMIN_ROLE_ID],
    "bewerbung":[MANAGER_ROLE_ID],
}

# ================== HTML TRANSCRIPT ==================
# HINWEIS: Füge hier deinen echten, langen HTML-Transcript-Code ein!
async def create_html_transcript(channel: discord.TextChannel) -> str:
    filename = f"transcript-{channel.id}.html"
    with open(filename, "w", encoding="utf-8") as f:
        f.write(f"<h1>Transcript für {channel.name}</h1>")
    return filename

# ================== CLOSE EMBEDS ==================
def make_close_log_embed(channel_name: str, owner_id: int, closed_by: discord.Member, force: bool = False) -> discord.Embed:
    now = datetime.now(timezone.utc).strftime("%d.%m.%Y um %H:%M Uhr")
    embed = discord.Embed(title="🗂️ Ticket geschlossen", color=0xed4245 if force else 0x5865f2)
    embed.add_field(name="📁 Kanal", value=f"`{channel_name}`", inline=True)
    embed.add_field(name="👤 Besitzer", value=f"<@{owner_id}>", inline=True)
    embed.add_field(name="🔒 Geschlossen von", value=closed_by.mention if closed_by else "Unbekannt", inline=True)
    embed.add_field(name="🕐 Zeitpunkt", value=now, inline=False)
    embed.set_footer(text="⚡ Sofortschließung" if force else "✅ Normal geschlossen")
    return embed

def make_dm_embed(channel_name: str, guild_name: str, closed_by: discord.Member, force: bool = False) -> discord.Embed:
    now = datetime.now(timezone.utc).strftime("%d.%m.%Y um %H:%M Uhr")
    embed = discord.Embed(
        title="📬 Dein Ticket wurde geschlossen",
        description=f"Dein Ticket auf **{guild_name}** wurde {'sofort ' if force else ''}geschlossen.\nDas vollständige Transkript findest du im Anhang.",
        color=0x5865f2,
    )
    embed.add_field(name="📁 Ticket", value=f"`{channel_name}`", inline=True)
    embed.add_field(name="🔒 Von", value=closed_by.mention if closed_by else "System", inline=True)
    embed.add_field(name="🕐 Uhrzeit", value=now, inline=False)
    embed.set_footer(text="Vielen Dank, dass du dich an uns gewandt hast! 💙")
    return embed

# ================== HELPER ==================
def _has_perm(user: discord.Member, ticket_type: str) -> bool:
    if user.id == OWNER_ID:
        return True
    if ticket_type not in TICKET_PERMISSIONS:
        return False
    return any(user.get_role(role_id) for role_id in TICKET_PERMISSIONS[ticket_type])

def _has_any_staff(user: discord.Member) -> bool:
    if user.id == OWNER_ID:
        return True
    all_staff = {STAFF_ROLE_ID, HELPER_ROLE_ID, MOD_ROLE_ID, MANAGER_ROLE_ID, ADMIN_ROLE_ID}
    return any(user.get_role(r) for r in all_staff)

async def lock_channel(channel, lock=True):
    overwrites = channel.overwrites
    everyone = channel.guild.default_role
    if everyone in overwrites:
        overwrites[everyone].send_messages = not lock
    else:
        overwrites[everyone] = discord.PermissionOverwrite(send_messages=not lock)
    await channel.edit(overwrites=overwrites)

async def send_transcript_and_close(channel, interaction_or_guild, owner_id, closed_by, force=False):
    guild = interaction_or_guild if isinstance(interaction_or_guild, discord.Guild) else interaction_or_guild.guild
    transcript_file = await create_html_transcript(channel)
    log_channel = guild.get_channel(TICKET_LOG_CHANNEL_ID)

    log_embed = make_close_log_embed(channel.name, owner_id, closed_by, force)
    if log_channel:
        try:
            await log_channel.send(embed=log_embed, file=discord.File(transcript_file, filename=f"transcript-{channel.name}.html"))
        except Exception as e:
            print(f"Fehler beim Senden ins Log-Channel: {e}")

    try:
        owner = await guild.fetch_user(owner_id)
        dm_embed = make_dm_embed(channel.name, guild.name, closed_by, force)
        await owner.send(embed=dm_embed)
        with open(transcript_file, 'rb') as f:
            await owner.send(file=discord.File(f, f"transcript-{channel.name}.html"))
    except discord.Forbidden:
        if log_channel:
            await log_channel.send(f"⚠️ Konnte keine DM an <@{owner_id}> senden (DMs deaktiviert).")
    except Exception as e:
        print(f"Fehler beim Senden der DM: {e}")
    try:
        os.remove(transcript_file)
    except:
        pass

# ================== USER HINZUFÜGEN / ENTFERNEN ==================
class AddUserSelectView(ui.View):
    def __init__(self, ticket_type: str, owner_id: int):
        super().__init__(timeout=60)
        self.add_item(UserSelectMenu("add", ticket_type, owner_id))

class RemoveUserSelectView(ui.View):
    def __init__(self, ticket_type: str, owner_id: int):
        super().__init__(timeout=60)
        self.add_item(UserSelectMenu("remove", ticket_type, owner_id))

class UserSelectMenu(ui.UserSelect):
    def __init__(self, action: str, ticket_type: str, owner_id: int):
        super().__init__(
            placeholder=f"Wähle Benutzer zum {'hinzufügen' if action == 'add' else 'entfernen'}",
            min_values=1, max_values=10
        )
        self.action = action
        self.ticket_type = ticket_type
        self.owner_id = owner_id

    async def callback(self, interaction: discord.Interaction):
        if not _has_perm(interaction.user, self.ticket_type):
            return await interaction.response.send_message("❌ Keine Berechtigung!", ephemeral=True)
        channel = interaction.channel
        added, removed, errors = [], [], []
        for user in self.values:
            try:
                if self.action == "add":
                    perms = channel.overwrites_for(user)
                    if perms.read_messages is True:
                        errors.append(f"{user.mention} ist bereits im Ticket")
                        continue
                    await channel.set_permissions(user, read_messages=True, send_messages=True)
                    added.append(user.mention)
                else:
                    if user.id == self.owner_id:
                        errors.append(f"{user.mention} ist der Ticket-Besitzer und kann nicht entfernt werden")
                        continue
                    await channel.set_permissions(user, overwrite=None)
                    removed.append(user.mention)
            except Exception as e:
                errors.append(f"{user.mention}: {str(e)}")
        embed = discord.Embed(color=discord.Color.green() if (added or removed) else discord.Color.red())
        if added:
            embed.add_field(name="✅ Hinzugefügt", value="\n".join(added), inline=False)
        if removed:
            embed.add_field(name="🚫 Entfernt", value="\n".join(removed), inline=False)
        if errors:
            embed.add_field(name="⚠️ Fehler", value="\n".join(errors[:5]), inline=False)
            embed.color = discord.Color.orange()
        await interaction.response.send_message(embed=embed, ephemeral=False)
        if added:
            await channel.send(f"👤 {', '.join(added)} wurde(n) von {interaction.user.mention} hinzugefügt.")
        if removed:
            await channel.send(f"🚫 {', '.join(removed)} wurde(n) von {interaction.user.mention} entfernt.")

# ================== RENAME MODAL ==================
class RenameModal(ui.Modal, title="Ticket umbenennen"):
    new_name = ui.TextInput(label="Neuer Name", placeholder="z.B. support-neuer-name", style=discord.TextStyle.short)
    def __init__(self, ticket_type: str, owner_id: int):
        super().__init__()
        self.ticket_type = ticket_type
        self.owner_id = owner_id
    async def on_submit(self, interaction: discord.Interaction):
        new_name = ''.join(c for c in self.new_name.value.strip().lower().replace(' ', '-') if c in "abcdefghijklmnopqrstuvwxyz0123456789-")
        if not new_name or len(new_name) > 100:
            return await interaction.response.send_message("❌ Ungültiger Name!", ephemeral=True)
        old_name = interaction.channel.name
        await interaction.channel.edit(name=new_name)
        await interaction.response.send_message(f"✅ Ticket umbenannt: `{old_name}` → `{new_name}`", ephemeral=False)

# ================== STAFF CONTROL VIEW ==================
class StaffActionSelect(ui.Select):
    def __init__(self):
        super().__init__(
            placeholder="⚙️  Staff-Aktion auswählen ...",
            min_values=1, max_values=1,
            custom_id="pickelsmp_staff_select",
            options=[
                discord.SelectOption(label="Ticket claimen", value="claim", description="Übernimm dieses Ticket", emoji="✅"),
                discord.SelectOption(label="User hinzufügen", value="add_user", description="Füge User zum Ticket hinzu", emoji="📥"),
                discord.SelectOption(label="User entfernen", value="remove_user", description="Entferne User aus dem Ticket", emoji="📤"),
                discord.SelectOption(label="Ticket umbenennen", value="rename", description="Vergib dem Ticket einen neuen Namen", emoji="✏️"),
                discord.SelectOption(label="Ticket schließen", value="close", description="Kanal sperren und Benutzer fragen", emoji="🔒"),
                discord.SelectOption(label="Sofort schließen ⚡", value="forceclose", description="Ticket sofort löschen – Transkript wird gespeichert", emoji="⚡"),
            ]
        )
    async def callback(self, interaction: discord.Interaction):
        ticket_type = interaction.channel.name.split('-')[0]
        owner_id = int(interaction.channel.topic) if interaction.channel.topic and interaction.channel.topic.isdigit() else 0

        if not _has_perm(interaction.user, ticket_type):
            return await interaction.response.send_message(
                embed=discord.Embed(description="❌ Du hast keine Berechtigung für diese Aktion.", color=0xed4245),
                ephemeral=True
            )
        action = self.values[0]
        if action == "claim":
            display_type = TICKET_LABELS.get(ticket_type, ticket_type.capitalize())
            new_name = f"{display_type}-{interaction.user.name}"
            try:
                await interaction.channel.edit(name=new_name)
            except:
                pass
            embed = discord.Embed(title="✅  Ticket übernommen", description=f"{interaction.user.mention} hat dieses Ticket geclaimed.", color=0x23a55a)
            embed.set_footer(text=f"Neuer Name: {new_name}")
            await interaction.response.send_message(embed=embed)
        elif action == "add_user":
            view = AddUserSelectView(ticket_type, owner_id)
            await interaction.response.send_message(embed=discord.Embed(title="📥  User hinzufügen", description="Wähle bis zu **10 Benutzer** aus.", color=0x5865f2), view=view, ephemeral=True)
        elif action == "remove_user":
            view = RemoveUserSelectView(ticket_type, owner_id)
            await interaction.response.send_message(embed=discord.Embed(title="📤  User entfernen", description="Wähle Benutzer aus.\n> Der Ticket-Besitzer kann nicht entfernt werden.", color=0xfaa61a), view=view, ephemeral=True)
        elif action == "rename":
            await interaction.response.send_modal(RenameModal(ticket_type, owner_id))
        elif action == "close":
            await lock_channel(interaction.channel, lock=True)
            embed = discord.Embed(title="🔐  Ticket abschließen?", description="Der Kanal wurde gesperrt.\n\n**Hast du noch offene Fragen?**\n› Wähle unten eine Option:", color=0xfaa61a)
            await interaction.response.send_message(embed=embed, view=CloseConfirmView())
        elif action == "forceclose":
            embed = discord.Embed(title="⚠️  Ticket sofort schließen?", description="Das Ticket wird **ohne weitere Rückfrage** gelöscht.\nDas Transkript wird trotzdem per DM und im Log gespeichert.", color=0xed4245)
            await interaction.response.send_message(embed=embed, view=ForceCloseConfirmView(ticket_type, owner_id))

class TicketControlView(ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(StaffActionSelect())

# ================== CLOSE VIEWS ==================
class ForceCloseConfirmView(ui.View):
    def __init__(self, ticket_type: str, owner_id: int):
        super().__init__(timeout=60)
        self.ticket_type = ticket_type
        self.owner_id = owner_id
    @ui.button(label="Ja, sofort schließen", style=discord.ButtonStyle.danger, emoji="⚠️")
    async def confirm_force_close(self, interaction: discord.Interaction, button: ui.Button):
        if not _has_perm(interaction.user, self.ticket_type):
            return await interaction.response.send_message("❌ Keine Berechtigung!", ephemeral=True)
        await interaction.response.send_message("⚡ Ticket wird sofort geschlossen...", ephemeral=False)
        await send_transcript_and_close(interaction.channel, interaction, self.owner_id, interaction.user, force=True)
        await asyncio.sleep(2)
        await interaction.channel.delete()
    @ui.button(label="Abbrechen", style=discord.ButtonStyle.secondary, emoji="❌")
    async def cancel(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.edit_message(content="❌ Vorgang abgebrochen.", view=None, embed=None)

class CloseConfirmView(ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    @ui.button(label="Ich habe noch Fragen", style=discord.ButtonStyle.primary, emoji="❓", custom_id="pickelsmp_questions_btn")
    async def still_questions(self, interaction: discord.Interaction, button: ui.Button):
        await lock_channel(interaction.channel, lock=False)
        await interaction.response.send_message("✅ Kanal entsperrt! Stell deine Fragen.", ephemeral=False)
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)
    @ui.button(label="Alles erledigt, schließen", style=discord.ButtonStyle.green, emoji="✅", custom_id="pickelsmp_finish_btn")
    async def close_now(self, interaction: discord.Interaction, button: ui.Button):
        ticket_type = interaction.channel.name.split('-')[0]
        owner_id = int(interaction.channel.topic) if interaction.channel.topic and interaction.channel.topic.isdigit() else 0
        if not _has_perm(interaction.user, ticket_type):
            return await interaction.response.send_message("❌ Keine Berechtigung!", ephemeral=True)
        await interaction.response.send_message("🔒 Ticket wird geschlossen...", ephemeral=False)
        await send_transcript_and_close(interaction.channel, interaction, owner_id, interaction.user, force=False)
        await asyncio.sleep(2)
        await interaction.channel.delete()

class UserCloseConfirmView(ui.View):
    def __init__(self, ticket_type: str, owner_id: int):
        super().__init__(timeout=60)
        self.ticket_type = ticket_type
        self.owner_id = owner_id
    @ui.button(label="Ja, schließen", style=discord.ButtonStyle.danger, emoji="🔒")
    async def confirm_close(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user.id != self.owner_id and not _has_any_staff(interaction.user):
            return await interaction.response.send_message("❌ Keine Berechtigung!", ephemeral=True)
        await interaction.response.send_message("🔒 Ticket wird geschlossen...", ephemeral=False)
        await send_transcript_and_close(interaction.channel, interaction, self.owner_id, interaction.user, force=True)
        await asyncio.sleep(2)
        await interaction.channel.delete()
    @ui.button(label="Abbrechen", style=discord.ButtonStyle.secondary, emoji="❌")
    async def cancel(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.edit_message(embed=discord.Embed(description="❌ Schließen abgebrochen.", color=0x4f545c), view=None)

class UserCloseView(ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    @ui.button(label="🔒 Ticket schließen", style=discord.ButtonStyle.red, custom_id="pickelsmp_user_close_btn")
    async def close_ticket(self, interaction: discord.Interaction, button: ui.Button):
        ticket_type = interaction.channel.name.split('-')[0]
        owner_id = int(interaction.channel.topic) if interaction.channel.topic and interaction.channel.topic.isdigit() else 0
        if interaction.user.id != owner_id and not _has_any_staff(interaction.user):
            return await interaction.response.send_message("❌ Du bist nicht berechtigt, dieses Ticket zu schließen.", ephemeral=True)
        embed = discord.Embed(title="🔐 Ticket schließen?", description="Bist du sicher, dass du dieses Ticket schließen möchtest?\n\n📄 Das Transkript wird dir per DM zugeschickt.\n🗑️ Der Kanal wird danach gelöscht.", color=0xed4245)
        await interaction.response.send_message(embed=embed, view=UserCloseConfirmView(ticket_type, owner_id), ephemeral=True)

# ================== TICKET PANEL CONFIG ==================
TICKET_OPTIONS = [
    discord.SelectOption(label="Support",            value="support",    description="Technische Probleme, Fragen oder allgemeine Hilfe",  emoji="🛠️"),
    discord.SelectOption(label="Bewerbung",          value="bewerbung",  description="Bewirb dich als Teammitglied auf PickelSMP",          emoji="📋"),
    discord.SelectOption(label="Report",             value="report",     description="Melde einen Spieler oder ein Problem",                emoji="🚨"),
    discord.SelectOption(label="Entbannungsantrag",  value="entbann",    description="Stelle einen Antrag auf Entsperrung",                 emoji="🔓"),
]

TICKET_COLORS = { "support": 0x5865f2, "bewerbung": 0x23a55a, "report": 0xf23f43, "entbann": 0xf0b232 }
TICKET_LABELS = { "support": "Support", "bewerbung": "Bewerbung", "report": "Report", "entbann": "Entbannungsantrag" }
TICKET_EMOJIS = { "support": "🛠️", "bewerbung": "📋", "report": "🚨", "entbann": "🔓" }
TICKET_GREETINGS = {
    "support":   "Beschreibe dein Anliegen so genau wie möglich. Unser Team ist bald bei dir!",
    "bewerbung": "Bitte stelle dich kurz vor und erkläre, warum du Teil unseres Teams werden möchtest.",
    "report":    "Gib bitte den Namen des Spielers und eine kurze Beschreibung des Vorfalls an.",
    "entbann":   "Erkläre bitte, warum du gebannt wurdest und warum du entbannt werden solltest.",
}

class TicketSelectMenu(ui.Select):
    def __init__(self):
        super().__init__(
            placeholder="✨  Wähle eine Ticket-Kategorie ...",
            min_values=1, max_values=1,
            custom_id="pickelsmp_panel_select",
            options=TICKET_OPTIONS,
        )
    async def callback(self, interaction: discord.Interaction):
        await self.view.create_ticket(interaction, self.values[0])

class TicketView(ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketSelectMenu())
    async def create_ticket(self, interaction: discord.Interaction, ticket_type: str):
        guild = interaction.guild
        user = interaction.user
        label = TICKET_LABELS.get(ticket_type, ticket_type.capitalize())
        emoji = TICKET_EMOJIS.get(ticket_type, "🎟️")
        color = TICKET_COLORS.get(ticket_type, 0x5865f2)
        greeting = TICKET_GREETINGS.get(ticket_type, "Schildere dein Anliegen.")
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False, send_messages=False),
            user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }
        allowed_roles = TICKET_PERMISSIONS.get(ticket_type, [])
        for role_id in allowed_roles:
            role = guild.get_role(role_id)
            if role:
                overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        owner_member = guild.get_member(OWNER_ID)
        if owner_member:
            overwrites[owner_member] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        category = discord.utils.get(guild.categories, name="Tickets") or await guild.create_category("Tickets")
        channel = await guild.create_text_channel(f"{ticket_type}-{user.name}", category=category, overwrites=overwrites)
        await channel.edit(topic=str(user.id))
        await interaction.response.send_message(f"✅ Dein **{label}**-Ticket wurde erstellt: {channel.mention}", ephemeral=True)
        mentions = " ".join([f"<@&{r}>" for r in TICKET_PERMISSIONS.get(ticket_type, []) if guild.get_role(r)])
        welcome_embed = discord.Embed(title=f"{emoji}  {label}-Ticket", description=f"Willkommen, {user.mention}! 👋\n\n{greeting}\n\n*Unser Team meldet sich so schnell wie möglich bei dir.*", color=color)
        welcome_embed.set_footer(text="PickelSMP • Ticket-System")
        welcome_embed.timestamp = discord.utils.utcnow()
        await channel.send(mentions, embed=welcome_embed)
        control_embed = discord.Embed(title="⚙️  Staff-Steuerung", description="Wähle im Dropdown unten eine Aktion aus.", color=0x5865f2)
        await channel.send(embed=control_embed, view=TicketControlView())
        user_close_embed = discord.Embed(title="🔒  Ticket schließen", description="Wenn dein Anliegen erledizt ist, kannst du das Ticket hier schließen.", color=0x23a55a)
        await channel.send(embed=user_close_embed, view=UserCloseView())

# ================== SLASH COMMANDS ==================
class TicketManagementCommands(app_commands.Group):
    def _get_ticket_type(self, channel):
        return channel.name.split('-')[0]
    def _in_ticket(self, channel):
        return channel.category and channel.category.name == "Tickets"

    @app_commands.command(name="add", description="Füge einen User zum Ticket hinzu")
    async def add_user(self, interaction: discord.Interaction, user: discord.Member):
        if not self._in_ticket(interaction.channel):
            return await interaction.response.send_message("❌ Nur in Ticket-Channels!", ephemeral=True)
        if not _has_perm(interaction.user, self._get_ticket_type(interaction.channel)):
            return await interaction.response.send_message("❌ Keine Berechtigung!", ephemeral=True)
        await interaction.channel.set_permissions(user, read_messages=True, send_messages=True)
        await interaction.response.send_message(f"✅ {user.mention} wurde zum Ticket hinzugefügt!", ephemeral=False)

    @app_commands.command(name="remove", description="Entferne einen User aus dem Ticket")
    async def remove_user(self, interaction: discord.Interaction, user: discord.Member):
        if not self._in_ticket(interaction.channel):
            return await interaction.response.send_message("❌ Nur in Ticket-Channels!", ephemeral=True)
        if not _has_perm(interaction.user, self._get_ticket_type(interaction.channel)):
            return await interaction.response.send_message("❌ Keine Berechtigung!", ephemeral=True)
        await interaction.channel.set_permissions(user, overwrite=None)
        await interaction.response.send_message(f"✅ {user.mention} wurde entfernt!", ephemeral=False)

    @app_commands.command(name="rename", description="Benenne das Ticket um")
    async def rename_ticket(self, interaction: discord.Interaction, neuer_name: str):
        if not self._in_ticket(interaction.channel):
            return await interaction.response.send_message("❌ Nur in Ticket-Channels!", ephemeral=True)
        if not _has_perm(interaction.user, self._get_ticket_type(interaction.channel)):
            return await interaction.response.send_message("❌ Keine Berechtigung!", ephemeral=True)
        new_name = ''.join(c for c in neuer_name.strip().lower().replace(' ', '-') if c in "abcdefghijklmnopqrstuvwxyz0123456789-")
        if not new_name or len(new_name) > 100:
            return await interaction.response.send_message("❌ Ungültiger Name!", ephemeral=True)
        old_name = interaction.channel.name
        await interaction.channel.edit(name=new_name)
        await interaction.response.send_message(f"✅ Umbenannt: `{old_name}` → `{new_name}`", ephemeral=False)

    @app_commands.command(name="close", description="Schließe das Ticket")
    async def close_ticket(self, interaction: discord.Interaction):
        if not self._in_ticket(interaction.channel):
            return await interaction.response.send_message("❌ Nur in Ticket-Channels!", ephemeral=True)
        ticket_type = self._get_ticket_type(interaction.channel)
        if not _has_perm(interaction.user, ticket_type):
            return await interaction.response.send_message("❌ Keine Berechtigung!", ephemeral=True)
        await lock_channel(interaction.channel, lock=True)
        embed = discord.Embed(title="🔐 Ticket abschließen?", description="Kanal gesperrt. Wähle unten:", color=0xfaa61a)
        await interaction.response.send_message(embed=embed, view=CloseConfirmView())

    @app_commands.command(name="forceclose", description="Schließe das Ticket SOFORT")
    async def force_close_ticket(self, interaction: discord.Interaction):
        if not self._in_ticket(interaction.channel):
            return await interaction.response.send_message("❌ Nur in Ticket-Channels!", ephemeral=True)
        ticket_type = self._get_ticket_type(interaction.channel)
        if not _has_perm(interaction.user, ticket_type):
            return await interaction.response.send_message("❌ Keine Berechtigung!", ephemeral=True)
        owner_id = int(interaction.channel.topic) if interaction.channel.topic and interaction.channel.topic.isdigit() else 0
        await interaction.response.send_message("⚡ Ticket wird sofort geschlossen...", ephemeral=False)
        await send_transcript_and_close(interaction.channel, interaction, owner_id, interaction.user, force=True)
        await asyncio.sleep(2)
        await interaction.channel.delete()

    @app_commands.command(name="claim", description="Übernimm das Ticket")
    async def claim_ticket(self, interaction: discord.Interaction):
        if not self._in_ticket(interaction.channel):
            return await interaction.response.send_message("❌ Nur in Ticket-Channels!", ephemeral=True)
        ticket_type = self._get_ticket_type(interaction.channel)
        if not _has_perm(interaction.user, ticket_type):
            return await interaction.response.send_message("❌ Keine Berechtigung!", ephemeral=True)
        display_type = TICKET_LABELS.get(ticket_type, ticket_type.capitalize())
        await interaction.channel.edit(name=f"{display_type}-{interaction.user.name}")
        await interaction.response.send_message(f"✅ **{interaction.user.mention} hat das Ticket übernommen!**", ephemeral=False)

# ================== BOT INITIALISIERUNG ==================
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

async def send_panel(channel: discord.TextChannel):
    embed = discord.Embed(
        title="🎟️  PickelSMP Support",
        description=(
            "Brauchst du Hilfe oder möchtest du etwas melden?\n"
            "Wähle unten die passende Kategorie aus – unser Team ist für dich da!\n\n"
            "🛠️  **Support** – Allgemeine Fragen & Probleme\n"
            "📋  **Bewerbung** – Werde Teil des Teams\n"
            "🚨  **Report** – Spieler oder Bugs melden\n"
            "🔓  **Entbannungsantrag** – Entsperrung beantragen"
        ),
        color=0x5865f2,
    )
    embed.set_footer(text="PickelSMP • Ticket-System  •  Antworte bitte auf Deutsch")
    embed.timestamp = discord.utils.utcnow()
    await channel.send(embed=embed, view=TicketView())

@bot.event
async def on_ready():
    print(f"✅ Bot ist online als {bot.user}")
    await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.watching, name="PickelSMP"))
    
    # Registrierung der Slash-Commands
    if not bot.tree.get_command("ticket"):
        bot.tree.add_command(TicketManagementCommands(name="ticket", description="Ticket Management"))
    await bot.tree.sync()
    print("Slash-Commands synchronisiert.")
    
    # Registrierung der persistenten Ansichten (Zwingend ohne Variablen!)
    bot.add_view(TicketView())
    bot.add_view(TicketControlView())
    bot.add_view(CloseConfirmView())
    bot.add_view(UserCloseView())
    print("Dauerhafte Ticket-Views wurden im Cache registriert.")

@bot.tree.command(name="panel", description="Erstellt das Ticket Panel (nur für Teammitglieder)")
async def panel(interaction: discord.Interaction):
    if not _has_any_staff(interaction.user):
        await interaction.response.send_message("❌ Du hast keine Berechtigung, das Panel zu erstellen.", ephemeral=True)
        return
    await interaction.response.send_message("✅ Sende Ticket-Panel...", ephemeral=True)
    await send_panel(interaction.channel)

@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return
    content = message.content.strip().lower()
    if content == "!ping":
        latency = round(bot.latency * 1000)
        await message.channel.send(f"🏓 Pong! `{latency} ms`")
    elif content == "!hilfe":
        help_text = (
            "**📋 Hilfe – Verfügbare Befehle**\n\n"
            "**Slash-Befehle (mit `/`)**\n"
            "• `/ticket add <user>` – Füge einen Benutzer zum Ticket hinzu\n"
            "• `/ticket remove <user>` – Entferne einen Benutzer aus dem Ticket\n"
            "• `/ticket rename <name>` – Benenne das Ticket um\n"
            "• `/ticket close` – Ticket schließen (mit Bestätigung)\n"
            "• `/ticket forceclose` – Ticket sofort schließen (ohne Nachfrage)\n"
            "• `/ticket claim` – Ticket übernehmen (claimen)\n"
            "• `/panel` – Erstellt das Ticket-Panel (nur für Staff)\n\n"
            "**Präfix-Befehle (mit `!`)**\n"
            "• `!ping` – Zeigt die aktuelle Latenz des Bots\n"
            "• `!hilfe` – Zeigt diese Hilfenachricht an"
        )
        await message.channel.send(help_text)

bot.run(TOKEN)
