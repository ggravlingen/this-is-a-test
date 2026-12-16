# Podd-städare

Hämtar nya avsnitt av dina poddar, tar bort den **inlagda reklamen** och lägger
ut ett privat RSS-flöde per podd som du prenumererar på i Overcast (eller valfri
poddapp).

## Kom igång

1. **Ställ in extern adress.** Under *Konfiguration*, slå på *Visa oanvända
   valfria konfigurationsalternativ* och fyll i `extern_url`: adressen som Home
   Assistant nås på från internet, t.ex. `https://abc123.ui.nabu.casa`.
   Overcast hämtar flödet från sina egna servrar, så en adress som bara
   fungerar hemma räcker inte.
2. **Starta add-on:en.** Första gången skapas en tom `/config/podd/poddar.yaml`
   med instruktioner. Finns inte mappen `/config/www` sedan tidigare
   skapas den, och då behöver du **starta om Home Assistant en gång** för att
   `/local/` ska fungera.
3. **Redigera `/config/podd/poddar.yaml`** (t.ex. med File editor- eller
   Studio Code Server-add-on:en):

   ```yaml
   poddar:
     - namn: Min podd
       url: https://exempel.se/podd/rss
     - namn: En annan podd
       url: https://exempel.se/annan-podd
       behall_avsnitt: 3
   ```

   `url` kan vara poddens RSS-adress (säkrast) eller dess webbsida.
   Ändringar läses in vid nästa kontroll, eller direkt om du startar om add-on:en.
4. **Öppna add-on:ens sida** med *Öppna webbgränssnitt* på Info-fliken eller
   *Podd-städare* i sidomenyn. Där finns:
   - adressen till en **OPML-fil med alla flöden**, med kopieringsknapp och
     nedladdningslänk. Filen skrivs om vid varje kontroll utifrån `poddar.yaml`,
     den externa adressen och nyckeln, så den stämmer alltid.
   - adressen till varje podds flöde och de senast städade avsnitten.
   - **diskanvändningen**: totalt i MB, ledigt utrymme och en stapel per podd.
   - knappen **Kontrollera nu**, så att ändringar i `poddar.yaml` slår igenom
     direkt.

   Samma adresser står också i loggen.
5. **I Overcast:** importera OPML-filen (på overcast.fm när du är inloggad)
   för att lägga till alla flöden på en gång, eller tryck **+ → Add URL** och
   klistra in en adress i taget. Avprenumerera på originalflödena så att du
   inte får avsnitten dubbelt.

## Inställningar

| Inställning | Standard | Betydelse |
|---|---|---|
| `extern_url` | – | Home Assistants adress från internet |
| `hemlig_nyckel` | slumpad | Egen hemlig del av adressen, minst 16 tecken (a–z, A–Z, 0–9, - och _) |
| `intervall_minuter` | 60 | Hur ofta nya avsnitt letas upp |
| `behall_avsnitt` | 5 | Antal senaste avsnitt i flödet (kan sättas per podd) |
| `pinga_overcast` | på | Ber Overcast läsa flödet direkt när ett avsnitt är klart |
| `notifiera` | på | Notis i Home Assistant om nya städade avsnitt, och när en podd har misslyckats tre kontroller i rad |

Add-on:en skickar också händelsen `podd_stadare_nytt_avsnitt` (med `podd`,
`titel`, `pauser`, `borttaget_sek`) som du kan använda i automationer.

## Bra att veta

- **Spara avsnitt:** tryck på stjärnan vid ett avsnitt på tilläggets sida så
  ligger det kvar i flödet, även när det inte längre hör till de
  `behall_avsnitt` senaste och även om poddens eget flöde tar bort det. Tryck
  igen för att sluta spara; då städas det bort vid nästa kontroll, som startar
  direkt.
- **Säkerhet:** filerna under `/local/` kräver ingen inloggning. Flödena skyddas
  bara av den hemliga nyckeln i adressen, så dela inte adressen. Väljer du en
  egen nyckel med `hemlig_nyckel`, gör den lång och svår att gissa. Byter du
  nyckel flyttas filerna. De gamla adresserna hänvisar då till de nya i 30
  dagar (med `itunes:new-feed-url`), så Overcast flyttar prenumerationerna själv.
- **AppArmor:** tillägget har en egen AppArmor-profil (`apparmor.txt`). Själva
  programmet får bara läsa och skriva `poddar.yaml`, `/config/www/podd` och
  sina egna filer, och bara starta ffmpeg. Resten av `/config` kommer det inte
  åt, trots att mappen är monterad.
- **Diskutrymme och säkerhetskopior:** ljudfilerna ligger i `/config/www/podd`
  men följer inte med i Home Assistants säkerhetskopior. De går att hämta och
  städa igen, och efter en återställning gör tillägget det av sig självt.
  Flöden och OPML följer med, så adresserna i Overcast fortsätter att fungera.
  Ett avsnitt är ca 50 MB; `behall_avsnitt` styr hur mycket plats det tar.
- **Om något ser fel ut:** loggen och notisen i Home Assistant visar för varje
  avsnitt hur många pauser som togs bort. Om ett reklamljud saknar partner rörs
  den delen inte, och det står i loggen.
- Reklam tas bort ur poddar som ligger hos **Acast** eller **Podspace**.
  Poddar på andra plattformar publiceras i flödet men utan att något tas
  bort. En ny plattform läggs till som en klass i `app/kallor/` som uppfyller
  protokollet `Reklamkalla` (`kanner_igen(ljud_url)` och `hitta_reklam(fil)`).
