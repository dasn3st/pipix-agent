"""Plugin-Katalog fuer den Maschinenraum der Weboberflaeche."""
import os


_PLUGINS = (
    dict(id='gmail', name='Gmail', icon='gmail', gruppe='Google', beschreibung='E-Mails suchen, lesen und mit Rueckfrage senden.',
         hilfe='https://developers.google.com/gmail/api', art='google', server='gmail'),
    dict(id='drive', name='Google Drive', icon='googledrive', gruppe='Google', beschreibung='Dateien und Dokumente in Drive finden und lesen.',
         hilfe='https://developers.google.com/drive/api', art='google', server='drive'),
    dict(id='sheets', name='Google Sheets', icon='googlesheets', gruppe='Google', beschreibung='Tabellen lesen und mit Freigabe bearbeiten.',
         hilfe='https://developers.google.com/sheets/api', art='google', server='tabellen'),
    dict(id='calendar', name='Google Kalender', icon='googlecalendar', gruppe='Google', beschreibung='Termine ansehen und mit Rueckfrage anlegen.',
         hilfe='https://developers.google.com/calendar/api', art='google', server='kalender'),
    dict(id='docs', name='Google Docs', icon='googledocs', gruppe='Google', beschreibung='Dokumente lesen, anlegen und erweitern.',
         hilfe='https://developers.google.com/docs/api', art='google', server='dokumente'),
    dict(id='slides', name='Google Slides', icon='googleslides', gruppe='Google', beschreibung='Praesentationen lesen und anlegen.',
         hilfe='https://developers.google.com/slides/api', art='google', server='praesentationen'),
    dict(id='tasks', name='Google Aufgaben', icon='googletasks', gruppe='Google', beschreibung='Aufgaben ansehen, anlegen und abhaken.',
         hilfe='https://developers.google.com/tasks', art='google', server='aufgaben'),
    dict(id='contacts', name='Google Kontakte', icon='googlecontacts', gruppe='Google', beschreibung='Kontakte durchsuchen (nur lesen).',
         hilfe='https://developers.google.com/people', art='google', server='kontakte'),
    dict(id='github', name='GitHub', icon='github', gruppe='Entwicklung', beschreibung='Repositories, Dateien, Issues und Pull Requests nutzen.',
         hilfe='https://docs.github.com/apps', art='github', server='github'),
    dict(id='slack', name='Slack', icon='slack', gruppe='Kommunikation', beschreibung='Arbeitsbereiche, Kanaele und Nachrichten anbinden.',
         hilfe='https://api.slack.com/authentication/oauth-v2', art='geplant'),
    dict(id='netlify', name='Netlify', icon='netlify', gruppe='Entwicklung', beschreibung='Websites und Deployments verwalten.',
         hilfe='https://docs.netlify.com/api-and-cli-guides/api-guides/get-started-with-api/', art='geplant'),
    dict(id='supabase', name='Supabase', icon='supabase', gruppe='Entwicklung', beschreibung='Projekte, Datenbanken und Backend-Dienste verwalten.',
         hilfe='https://supabase.com/docs/reference/api/introduction', art='geplant'),
    dict(id='cloudflare', name='Cloudflare', icon='cloudflare', gruppe='Entwicklung', beschreibung='DNS, Domains und Cloudflare-Dienste verwalten.',
         hilfe='https://developers.cloudflare.com/api/', art='geplant'),
    dict(id='notion', name='Notion', icon='notion', gruppe='Arbeit', beschreibung='Seiten, Wissenssammlungen und Aufgaben nutzen.',
         hilfe='https://developers.notion.com/', art='geplant'),
    dict(id='atlassian', name='Jira & Confluence', icon='atlassian', gruppe='Arbeit', beschreibung='Vorgänge, Projekte und Teamwissen anbinden.',
         hilfe='https://developer.atlassian.com/cloud/', art='geplant'),
    dict(id='microsoft365', name='Microsoft 365', icon='microsoft', gruppe='Arbeit', beschreibung='Outlook, OneDrive und Kalender anbinden.',
         hilfe='https://learn.microsoft.com/graph/overview', art='geplant'),
)


def katalog():
    """Liefert Plugin-Karten und den realen Verbindungsstatus ohne Zugangsdaten."""
    import github_mcp
    import google_mcp
    import mcp

    server = mcp.server_liste(nur_aktive=False)
    google_da = os.path.isfile(google_mcp.ZUGANG)
    github_da = os.path.isfile(github_mcp.DATEI)
    aus = []
    for p in _PLUGINS:
        verbunden = False
        if p['art'] == 'google':
            conf = server.get(p['server'])
            verbunden = google_da and isinstance(conf, dict) and conf.get('aktiv', True)
        elif p['art'] == 'github':
            conf = server.get(p['server'])
            verbunden = github_da and isinstance(conf, dict) and conf.get('aktiv', True)
        status = 'verbunden' if verbunden else 'enthalten' if p['art'] in ('google', 'github') else 'geplant'
        aus.append(dict(p, status=status, verbunden=bool(verbunden)))
    return aus
