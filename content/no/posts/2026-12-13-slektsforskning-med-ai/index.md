---
title: "Slektsforskning med AI: maskinen leser, jeg bekrefter"
date: "2026-12-13T12:00:00+01:00"
lastmod: "2026-12-13T12:00:00+01:00"
draft: true
slug: "slektsforskning-med-ai"
translationKey: "genealogy-with-ai"
auto_enrich: false
auto_translate: false
summary: "Hvordan jeg bruker AI i slektsforskning uten å la den finne på slektninger: én database for fakta, kildekrav på alt og en regel om at maskinlest tekst aldri er bekreftet før jeg har sett originalen."
math: false
mermaid: false
featured: false
description: "Slik bruker jeg AI i slektsforskning: Gramps Web for fakta, Git for metoden, kildekrav på alt og en fast regel om at maskinlest tekst aldri er bekreftet."
keywords:
  - slektsforskning med AI
  - Gramps Web
  - kildekritikk
  - gravsteiner som kilde
categories:
  - Personal
tags:
  - Genealogy
  - Gramps
  - AI
  - Claude
series: []
series_order: null
social:
  enabled: true
  language: "inherit"
  regenerate: false
---

En språkmodell er utmerket til å lese en skannet kirkebok. Den er like flink til å lage en tippoldefar som aldri har eksistert. Begge deler skjer med samme selvsikre tone, og det er hele problemet med AI i slektsforskning.

Så jeg bygde prosjektet rundt én regel: maskinen kan lese, sortere og foreslå. Den kan aldri bekrefte.

## To steder, to jobber

Fakta om personer ligger i [Gramps Web](https://www.grampsweb.org/), en åpen slektsdatabase som kjører på min egen server hjemme. Hvordan vi kom fram til dem, ligger i et Git-repository: arbeidslogg per økt, åpne spørsmål, metodenotater per kilde og beslutninger med dato.

Skillet er bevisst. Databasen svarer på *hva vi vet*. Repoet svarer på *hvordan vi vet det*, og hvem som sa det. Når et årstall endrer seg om et halvt år, skal jeg kunne se hvorfor.

## Alle fakta har en kilde og en tillitsgrad

Hvert faktum i databasen har en kildehenvisning med en etikett for hvor sikkert det er. Kildene rangeres:

- **Kirkebøker og folketellinger** er primærkilden når de finnes.
- **Gravsteiner** slår trykte bygdebøker, jubileumshefter og nettdatabaser på datoer. En gravstein lages kort tid etter dødsfallet. Et jubileumshefte skrives ofte flere tiår senere, etter hukommelsen.
- **Andres slektstrær** (MyHeritage, FamilySearch og lignende) er bare tips. De merkes «ubekreftet spor» og importeres aldri i bulk, uansett hvor fristende tusenvis av ferdige navn ser ut.

## Maskinlest er ikke bekreftet

Når AI-en leser en gravstein eller en side fra en folketelling, får resultatet aldri høyeste tillitsgrad. Først når jeg selv har sett originalen og sammenlignet, blir det bekreftet. Det koster tid, men det er den eneste måten å fange at «1891» egentlig var «1897».

Det samme gjelder Digitalarkivet. Når AI-assistenten min har prøvd å hente sider derfra automatisk, har den blitt stoppet, og det er greit. Jeg leser oppføringen og limer inn teksten. AI-en gjør resten av jobben: kryssjekker navn, finner hull og foreslår hva neste kilde bør være.

## Levende personer

Nettstedet viser døde personer fullt ut. Levende vises bare når jeg har merket dem eksplisitt i databasen, og da bare med navn, fødselsår og familiekobling. Filteret ligger i koden som bygger siden, ikke i hukommelsen til den som publiserer.

## Hva AI faktisk tilfører

Ikke svarene. Tempoet. Den transkriberer et hefte på seksten sider på minutter, holder orden på hundre personer på tvers av kilder og husker hvilke spor som er sjekket. Det frigjør tiden til det som faktisk krever et menneske: å se på originalen og avgjøre om det stemmer.

Resultatet ligger på [slekt.bengt.no](https://slekt.bengt.no/).
