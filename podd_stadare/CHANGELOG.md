# Ändringslogg

## 0.11.1
- Stjärnan sparar i bakgrunden: sidan laddas inte om och hoppar inte upp
  till toppen.

## 0.11.0
- Spara avsnitt: en stjärna vid varje avsnitt på sidan. Sparade avsnitt ligger
  kvar i flödet och på disken tills stjärnan tas bort, även när de är äldre än
  `behall_avsnitt` eller har försvunnit ur poddens eget flöde.

## 0.10.1
- Rättar 0.10.0, där tillägget inte startade ("No module named 'flode'").
  AppArmor-profilen tillät filerna i `/app` men inte att lista själva mappen,
  så Python hittade inte sina moduler. Samma rättelse för övriga mappar.

## 0.10.0
- Egen AppArmor-profil. Själva programmet (Python och ffmpeg) körs i en
  strikt underprofil: det kommer bara åt `poddar.yaml`, `/config/www/podd`,
  sina egna filer och nätverket, och kan bara starta ffmpeg och ffprobe.
  Säkerhetsbetyget i Home Assistant går från 7 till 8.
- Koden förkompileras när imagen byggs.

## 0.9.0
- Ljudfilerna följer inte längre med i Home Assistants säkerhetskopior. De
  ligger nu i undermappen `__pycache__`, som Supervisor alltid hoppar över.
  Befintliga filer flyttas automatiskt vid start. Flöden och OPML följer
  fortfarande med, så adresserna i Overcast är oförändrade.
- Saknas en ljudfil, till exempel efter en återställd säkerhetskopia, städas
  avsnittet om automatiskt.
- Halvfärdiga nedladdningar följer inte med i tilläggets egen säkerhetskopia.

## 0.8.0
- Byts den hemliga nyckeln fortsätter de gamla adresserna att fungera i 30
  dagar och hänvisar Overcast till de nya (`itunes:new-feed-url`). Overcast
  flyttar prenumerationerna själv; du behöver inte importera något på nytt.
- Notis i Home Assistant när en podd har misslyckats tre kontroller i rad.
  Den försvinner av sig själv när podden fungerar igen.
- Ett fel i `poddar.yaml` stoppar inte längre tillägget; det visas på sidan
  och ger en notis.

## 0.7.0
- Sidan: diskanvändning, med total i MB, ledigt utrymme på disken och en
  stapel per podd (störst först).

## 0.6.1
- Sidan: OPML-adressen visas högst upp och direkt från start, inte först när
  den första (ibland långa) kontrollen är klar.
- Sidan: knapp för att gå tillbaka.

## 0.6.0
- Egen sida i Home Assistant (ingress): OPML-adress och flödesadresser med
  kopieringsknappar, senast städade avsnitt och knappen "Kontrollera nu".
- Rättat: notiser och händelser till Home Assistant nådde inte fram, eftersom
  miljövariabeln med Supervisor-nyckeln inte kom fram till programmet.
- Rättat: meddelandet om att starta om Home Assistant när `www` skapats
  visades aldrig.

## 0.5.0
- Skriver `poddar.opml` med alla reklamfria flöden vid varje kontroll, för
  import i Overcast i ett steg. Adressen står i loggen.
- Avsnittsbeskrivningen lämnas orörd; "(reklamfri)" står bara i poddens titel.

## 0.4.0
- Tar bort reklam allra först och allra sist i avsnitt (bara ett markörljud),
  för både Acast och Podspace.
- Använder avsnittets längd enligt flödet för att välja rätt tolkning när
  markörljuden inte går jämnt upp.

## 0.3.1
- Lokal `poddar.yaml` hålls utanför repot. Ny, ren historik i repot.

## 0.3.0
- Protokoll per reklamplattform (`kallor/`): Acast och nytt stöd för Podspace
  (bl.a. Dagens industris poddar). Källan väljs automatiskt eller med `kalla:`.
- Ny installation får en tom `poddar.yaml` i stället för ett poddexempel.

## 0.2.0
- Ny valfri inställning `hemlig_nyckel` för att välja den hemliga delen av flödesadressen själv.

## 0.1.1
- Tar bort halvfärdiga nedladdningar om add-on:en stoppas mitt i en städning.

## 0.1.0
- Första versionen: tar bort Acast-reklam (inramad av Acasts tvåtonsljud) och
  publicerar privata RSS-flöden under /local/podd/.
