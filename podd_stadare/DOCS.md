# Podd-städare

Hämtar nya avsnitt av dina poddar, tar bort den **inlagda reklamen** och lägger
ut ett privat RSS-flöde per podd som du prenumererar på i Overcast (eller valfri
poddapp).

## Så hittas reklamen

Poddplattformarna lägger in reklam när avsnittet laddas ner och ramar in varje
reklampaus med ett eget kort markörljud. Add-on:en har ett protokoll per
plattform (en *källa*) som vet hur just den plattformens markörer ser ut, och
klipper bort allt mellan dem. Poddens egen jingel och reklam som programledaren
läser upp utanför markörerna behålls. Ljudet kodas inte om.

| Källa | Plattform | Känns igen på | Upplägg |
|---|---|---|---|
| `acast` | Acast (bl.a. Aftonbladet) | `*.acast.com` | Två toner i början och slutet av varje paus |
| `podspace` | Podspace (bl.a. Dagens industri, Expressen) | `*.pod.space` | Tonljud i början och slutet av varje paus |
| `ingen` | Övriga | – | Avsnittet publiceras orört |

Reklam allra först eller allra sist i ett avsnitt har bara *ett* markörljud
(i slutet respektive början). Add-on:en prövar de möjliga tolkningarna och
väljer den som ger en längd närmast avsnittets längd enligt flödet.

Källan väljs automatiskt utifrån var avsnittets ljudfil ligger, men kan anges
med `kalla:` per podd i `poddar.yaml`.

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
| `notifiera` | på | Notis i Home Assistant om nya städade avsnitt |

Add-on:en skickar också händelsen `podd_stadare_nytt_avsnitt` (med `podd`,
`titel`, `pauser`, `borttaget_sek`) som du kan använda i automationer.

## Bra att veta

- **Säkerhet:** filerna under `/local/` kräver ingen inloggning. Flödena skyddas
  bara av den hemliga nyckeln i adressen, så dela inte adressen. Väljer du en
  egen nyckel med `hemlig_nyckel`, gör den lång och svår att gissa. Byter du
  nyckel flyttas filerna och du behöver prenumerera på den nya adressen i Overcast.
- **Diskutrymme och säkerhetskopior:** ljudfilerna ligger i `/config/www/podd`
  och kommer med i Home Assistants säkerhetskopior. Ett avsnitt är ca 50 MB, så
  håll nere `behall_avsnitt`.
- **Om något ser fel ut:** loggen och notisen i Home Assistant visar för varje
  avsnitt hur många pauser som togs bort. Om ett reklamljud saknar partner rörs
  den delen inte, och det står i loggen.
- Poddar på plattformar utan källa publiceras i flödet men utan att något tas
  bort. En ny plattform läggs till som en klass i `app/kallor/` som uppfyller
  protokollet `Reklamkalla` (`kanner_igen(ljud_url)` och `hitta_reklam(fil)`).
