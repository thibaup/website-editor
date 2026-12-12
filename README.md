# Thiberta Studio

Windows-editor voor de [website van Atletiekclub Sparta Bornem](https://github.com/thibaup/sparta-bornem). Bewerk nieuws, kalender, clubrecords, webpagina’s, teamgegevens, albums en documenten. Bekijk de opgeslagen versie in je browser en controleer de lijst met bestanden voordat je publiceert.

**[Download de Windows-editor](https://github.com/thibaup/thiberta-studio/releases/latest/download/ThibertaWebsiteEditor.exe)** · [Versies en wijzigingen](https://github.com/thibaup/thiberta-studio/releases)

## Aan de slag

1. Bewaar `ThibertaWebsiteEditor.exe` in een eigen map waarin je mag schrijven. Je hebt geen Python nodig om de Windows-versie te gebruiken.
2. Open de editor. Kies **Bestaande website openen** en wijs de map met `index.html` aan. Met **Nieuwe kopie downloaden** kun je ook een verse kopie van de website ophalen. Daarvoor heb je [Git voor Windows](https://git-scm.com/downloads/win) nodig.
3. Bewerk je pagina en sla lokaal op met **Ctrl+S**. Bij fotoalbums en veelgestelde vragen worden wijzigingen direct opgeslagen. **Ctrl+K** zoekt in de hele website. **Ctrl+P** opent een lokaal voorbeeld en **F1** toont de sneltoetsen.
4. Met **Publiceren** bekijk je alle gewijzigde bestanden. Geef je wijzigingen een naam en kies **Nu publiceren**. Publiceren vereist Git en schrijfrechten op de website.

### Overstappen van versie 1

Sla je werk op en sluit de oude editor. Bewaar de nieuwe download in een eigen map en kies bij de eerste start je bestaande websitemap. Je kunt ook het oude programma vervangen in de map met `index.html`. Een map `Website` naast het programma krijgt voorrang. De editor onthoudt een zelfgekozen pad per programmamap in `%LOCALAPPDATA%\Thiberta Studio`.

## Updates

- De Windows-editor controleert bij het opstarten op nieuwe releases. Via **Meer → Controleren op editorupdates** kun je dit ook zelf doen. Na je toestemming controleert de editor de bestandsgrootte en SHA-256 van de download. De vorige versie blijft bewaard als `*.previous.exe`. Open de editor opnieuw om de nieuwe versie te gebruiken.
- **Meer → Website bijwerken via Git** haalt wijzigingen op uit [sparta-bornem](https://github.com/thibaup/sparta-bornem). Sla je werk eerst op. De editor haalt websitewijzigingen alleen op via deze opdracht of tijdens het publiceren.
- De [verwijzing voor versie 1](https://github.com/thibaup/sparta-bornem/blob/main/update.json) blijft op de oude locatie. Versie 2 gebruikt uitsluitend het [updatebestand van de laatste stabiele Studio-release](https://github.com/thibaup/thiberta-studio/releases/latest/download/update.json).

## Ontwikkelen op Windows

Gebruik Python 3.11 met Tk, Git en twee afzonderlijke mappen naast elkaar. Een lokale kopie van de echte website levert de pagina’s en mediabestanden voor de integratietests.

```powershell
git clone https://github.com/thibaup/thiberta-studio.git
git clone --depth 1 https://github.com/thibaup/sparta-bornem.git Website
Set-Location thiberta-studio
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-editor.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe ThibertaWebsiteEditor.py
```

Met `--website "D:\pad\naar\site"` kies je voor één sessie een andere map. De tests voor publiceren gebruiken tijdelijke lokale Git-repositories.

## Een nieuwe versie uitbrengen

1. Verhoog `APP_VERSION` in `config.py` en de vier versievelden in `version_info.txt`. Gebruik vier getallen, bijvoorbeeld `2.0.2.0`.
2. Voer de tests uit. Commit en push de wijzigingen in deze repository. Bouw daarna met `.\.venv\Scripts\python.exe build_release.py --notes "Korte toelichting"`. De build test het programma en schrijft het updatebestand met de juiste URL, grootte en SHA-256.
3. Maak in **thibaup/thiberta-studio** een GitHub-release van de geteste commit. Gebruik de tag die de build toont, bijvoorbeeld `v2.0.2`. Upload **beide** bestanden uit `dist` met exact de namen `ThibertaWebsiteEditor.exe` en `update.json`. Publiceer de release als nieuwste stabiele versie zodra beide bestanden aanwezig zijn.
4. Controleer de twee downloadlinks hierboven. De verwijzing in de websiterepository blijft op de eerste overstapversie staan en verwijst altijd naar de nieuwste stabiele download.
