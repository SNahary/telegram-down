import argparse
import asyncio
import logging
import os
import re

from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telethon.tl.types import DocumentAttributeVideo, DocumentAttributeFilename, PeerChannel
from tqdm import tqdm

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

# Charger les variables d'environnement
load_dotenv()

api_id = int(os.getenv("API_ID", 0))
api_hash = os.getenv("API_HASH", "")

if not api_id or not api_hash:
    raise SystemExit("API_ID et API_HASH doivent etre definis dans le fichier .env")

DOWNLOAD_DIR = "tel_downloads"
MAX_CONCURRENT_DOWNLOADS = 1
RETRY_LIMIT = 3

# Liens directs (ou charger depuis fichier avec --file)
links = [
    "https://t.me/akgratuit/174",
    "https://t.me/akgratuit/175",
    "https://t.me/akgratuit/176",
]


def load_links_from_file(filename):
    """Charge les liens depuis un fichier texte (un lien par ligne, '#' pour commenter)."""
    # utf-8-sig : ignore le BOM ajoute par le Bloc-notes / PowerShell
    with open(filename, "r", encoding="utf-8-sig") as f:
        return [line.strip() for line in f if line.strip() and not line.lstrip().startswith("#")]


# Liens acceptes :
#   https://t.me/<nom>/<msg>                public
#   https://t.me/c/<id>/<msg>               prive (le compte doit etre membre)
#   https://t.me/<nom|c/id>/<sujet>/<msg>   message dans un sujet de groupe
_LINK_RE = re.compile(r"https?://t\.me/(c/)?([^/?#]+)/(?:\d+/)?(\d+)")


def parse_link(link):
    """Retourne (chaine, msg_id) : chaine est un nom (str) si publique, un id (int) si privee."""
    match = _LINK_RE.match(link.strip())
    if not match:
        raise ValueError(f"Lien invalide: {link}")
    channel = match.group(2)
    if match.group(1):
        if not channel.isdigit():
            raise ValueError(f"Lien prive invalide: {link}")
        channel = int(channel)
    return channel, int(match.group(3))


def get_media_type(message):
    """Determine le type de media: 'video', 'photo', 'document' ou None."""
    if message.video is not None:
        return "video"
    if message.photo is not None:
        return "photo"
    if message.document:
        if any(isinstance(attr, DocumentAttributeVideo) for attr in (message.document.attributes or [])):
            return "video"
        return "document"
    return None


def get_filename(message, channel, msg_id):
    """Determine le nom de fichier a partir du media."""
    # Tenter de recuperer le nom original depuis les attributs du document
    if message.document:
        for attr in (message.document.attributes or []):
            if isinstance(attr, DocumentAttributeFilename):
                return f"{channel}_{msg_id}_{attr.file_name}"

    media_type = get_media_type(message)
    if media_type == "video":
        return f"{channel}_{msg_id}.mp4"
    if media_type == "photo":
        return f"{channel}_{msg_id}.jpg"
    return f"{channel}_{msg_id}"


def progress_callback(progress_bar):
    def callback(current, total):
        progress_bar.total = total
        progress_bar.n = current
        progress_bar.refresh()
    return callback


# Cache des entites pour eviter les appels API repetitifs sur le meme channel
_entity_cache = {}
_dialogs_loaded = False


async def resolve_entity(client, channel):
    global _dialogs_loaded
    if channel not in _entity_cache:
        if isinstance(channel, int):
            # Chaine privee : Telethon ne la trouve que si elle est deja dans la session.
            # Sinon, on charge une fois la liste des conversations du compte pour la remplir.
            try:
                entity = await client.get_entity(PeerChannel(channel))
            except ValueError:
                if not _dialogs_loaded:
                    log.info("Chargement des conversations du compte (chaine privee %s)...", channel)
                    await client.get_dialogs()
                    _dialogs_loaded = True
                try:
                    entity = await client.get_entity(PeerChannel(channel))
                except ValueError:
                    raise ValueError(
                        f"Chaine privee {channel} introuvable : le compte doit en etre membre"
                    ) from None
        else:
            entity = await client.get_entity(channel)
        _entity_cache[channel] = entity
    return _entity_cache[channel]


async def download_media(client, link, semaphore):
    async with semaphore:
        for attempt in range(RETRY_LIMIT):
            try:
                channel, msg_id = parse_link(link)
                entity = await resolve_entity(client, channel)
                message = await client.get_messages(entity, ids=msg_id)

                if not message or not message.media:
                    log.warning("Aucun media: %s", link)
                    return

                media_type = get_media_type(message)
                if media_type is None:
                    log.info("Ignore (type non supporte): %s", link)
                    return

                filename = get_filename(message, channel, msg_id)
                filepath = os.path.join(DOWNLOAD_DIR, filename)

                # Ne pas re-telecharger un fichier existant
                if os.path.exists(filepath):
                    log.info("Deja telecharge, ignore: %s", filename)
                    return

                with tqdm(unit="B", unit_scale=True, desc=filename) as pbar:
                    await client.download_media(
                        message,
                        file=filepath,
                        progress_callback=progress_callback(pbar),
                    )

                log.info("Telecharge (%s): %s", media_type, filename)
                return

            except FloodWaitError as e:
                log.warning("Flood wait: %ds", e.seconds)
                await asyncio.sleep(e.seconds)

            except Exception as e:
                log.error("Erreur (%d/%d) %s: %s", attempt + 1, RETRY_LIMIT, link, e)
                await asyncio.sleep(2)

        log.error("Echec apres %d tentatives: %s", RETRY_LIMIT, link)


async def download_channel(client, channel_name, limit=50):
    log.info("Recuperation messages de %s", channel_name)
    entity = await client.get_entity(channel_name)
    messages = await client.get_messages(entity, limit=limit)

    media_links = []
    for msg in messages:
        if get_media_type(msg) is not None:
            media_links.append(f"https://t.me/{channel_name}/{msg.id}")

    log.info("Trouves %d medias dans %s", len(media_links), channel_name)
    return media_links


async def main(link_list):
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_DOWNLOADS)

    async with TelegramClient("session", api_id, api_hash) as client:

        # OPTION 1: liens directs (liste `links` ou fichier passe avec --file)
        tasks = [download_media(client, link, semaphore) for link in link_list]

        # OPTION 2: telecharger une chaine complete
        # channel_links = await download_channel(client, "channelname", limit=100)
        # tasks = [download_media(client, link, semaphore) for link in channel_links]

        await asyncio.gather(*tasks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Telecharge les medias de messages Telegram.")
    parser.add_argument("--file", help="fichier texte des liens a telecharger (un par ligne)")
    args = parser.parse_args()

    link_list = load_links_from_file(args.file) if args.file else links
    if not link_list:
        raise SystemExit("Aucun lien a telecharger.")
    asyncio.run(main(link_list))