# Telegram down

Script Python qui télécharge les vidéos, photos et documents de messages Telegram à partir de leurs liens
(`https://t.me/<chaîne>/<n° du message>`), ou les derniers médias d'une chaîne entière.

## Prérequis

- Python 3.10 ou plus récent
- Un compte Telegram et ses identifiants d'API : sur <https://my.telegram.org> → *API development tools*,
  créez une application et notez l'**api_id** et l'**api_hash**.

## Installation

```powershell
cd "Telegram down"
python -m venv venv
.\venv\Scripts\Activate.ps1          # Linux/macOS : source venv/bin/activate
pip install -r requirements.txt
```

Copiez le modèle `.env.exemple` en `.env`, puis renseignez vos identifiants :

```powershell
Copy-Item .env.exemple .env           # Linux/macOS : cp .env.exemple .env
```

```
API_ID=1234567
API_HASH=0123456789abcdef0123456789abcdef
```

## Utilisation

1. Listez vos liens, au choix :
   - dans un fichier texte, un lien par ligne ; les lignes commençant par `#` sont ignorées.
     Le fichier `liens.txt` fourni sert de modèle ;
   - ou directement dans la liste `links` de `download.py`.
2. Lancez le script (avec le venv activé) :
   ```powershell
   python download.py --file liens.txt    # liens du fichier
   python download.py                     # liens de la liste `links`
   ```
3. **Premier lancement :** Telegram demande votre numéro de téléphone (format `+33...`), puis le code reçu
   dans l'application. Un fichier `session.session` est créé, et les lancements suivants ne demandent plus rien.

Formats de liens acceptés (lien obtenu par *Copier le lien du message* dans Telegram) :

| Lien | Cas |
|---|---|
| `https://t.me/<nom>/<n°>` | chaîne ou groupe public |
| `https://t.me/c/<id>/<n°>` | chaîne ou groupe privé : votre compte doit en être membre |
| `https://t.me/<nom ou c/id>/<sujet>/<n°>` | message dans un sujet de groupe |

Les fichiers sont enregistrés dans `tel_downloads/`, sous la forme `<chaîne>_<n°>.mp4` (ou sous leur nom d'origine
s'il existe). Les fichiers déjà présents sont ignorés : vous pouvez relancer le script sans tout retélécharger.

### Télécharger une chaîne entière

Dans `main()`, commentez l'option 1 et décommentez l'option 2, puis remplacez `"channelname"` par le nom de la
chaîne. `limit=100` règle le nombre de derniers messages parcourus.

## Réglages (en haut de `download.py`)

| Variable | Rôle | Défaut |
|---|---|---|
| `DOWNLOAD_DIR` | Dossier de destination | `tel_downloads` |
| `MAX_CONCURRENT_DOWNLOADS` | Téléchargements simultanés | `1` |
| `RETRY_LIMIT` | Tentatives par fichier en cas d'erreur | `3` |

## À savoir

- **`.env` et `session.session` sont secrets :** la session donne accès à votre compte Telegram. Ne les partagez
  pas et ne les publiez pas. Le `.gitignore` les exclut de Git, avec `venv/` et `tel_downloads/`.
- Au premier lien privé, le script charge une fois la liste de vos conversations pour retrouver la chaîne :
  cela peut prendre quelques secondes.
- Quand Telegram limite les requêtes (*flood wait*), le script attend le délai imposé puis reprend tout seul.

## Licence

Distribué sous licence MIT : voir [LICENSE](LICENSE).
