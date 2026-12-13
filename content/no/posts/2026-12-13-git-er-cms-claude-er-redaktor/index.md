---
title: "Git er CMS-et mitt, og Claude er redaktøren"
date: "2026-12-13T12:30:00+01:00"
lastmod: "2026-12-13T12:30:00+01:00"
draft: true
slug: "git-er-cms-claude-er-redaktor"
translationKey: "git-cms-claude-editor"
auto_enrich: false
auto_translate: false
summary: "Jeg hadde en publiseringsløsning med tester, skjemaer og seks tusen linjer Python, og null publiserte artikler. Nå er flyten en samtale, en pull request og ett ja."
math: false
mermaid: false
featured: false
description: "Hvorfor bengt.no gikk fra tung publiseringsautomasjon til en enkel flyt: Markdown i Git, Claude som skriver utkast, og ett ja før noe går live."
keywords:
  - Git som CMS
  - Hugo
  - Claude som redaktør
  - publiseringsflyt
categories:
  - Technology
tags:
  - Hugo
  - Git
  - GitOps
  - Claude
  - AI
series: []
series_order: null
social:
  enabled: true
  language: "inherit"
  regenerate: false
---

I november bygde jeg en publiseringsløsning for denne siden. Den hadde valideringsskjemaer, automatisk metadata via API, oversettelsesutkast, tittelkort, utkast til LinkedIn og en testsuite som tok et minutt å kjøre. En måned senere hadde den publisert nøyaktig null artikler.

Problemet var ikke verktøyet. Problemet var terskelen.

## Hva som var for tungt

Hver artikkel måtte ha en beskrivelse på mellom 150 og 160 tegn, ellers stoppet hele bygget. Metadata skulle helst fylles ut av et API-kall som ble fakturert separat. Kategorier og stikkord måtte stå på en godkjent liste. Alt dette er fornuftig hver for seg. Samlet ble det en skranke mellom en idé og en publisert tekst.

## Hva flyten er nå

Innholdet er fortsatt Markdown i Git, bygget med Hugo og lastet opp til et vanlig webhotell. Ingen database, ingen abonnementsbasert CMS. Det som er endret, er hvem som gjør jobben:

1. Jeg gir Claude et tema, noen stikkord eller et grovt utkast.
2. Claude skriver artikkelen i en egen gren, fyller ut metadata og åpner en pull request. Artikkelen er fortsatt et utkast.
3. Utkastet bygges til en forhåndsvisning jeg kan lese på mobilen.
4. Når jeg sier «publiser», settes `draft: false`, pull requesten merges og siden er oppdatert noen minutter senere.

Reglene for hvordan Claude skal jobbe ligger i en `AGENTS.md`-fil i repoet. Den samme filen kan leses av andre assistenter, så jeg er ikke låst til én leverandør.

## Ett menneskelig ja

Den viktigste regelen er den enkleste: ingenting går live uten at jeg har sagt ja til akkurat den artikkelen. En merge til `main` er en publisering, og den gjør jeg ikke på autopilot.

Kvalitetskravene er fortsatt der, men de varsler i stedet for å stoppe. En beskrivelse på 140 tegn er et forbedringsforslag, ikke en feil.

## Prisen

Teksten starter som Claudes forslag, ikke mine ord. Det betyr at jeg må lese hvert utkast som en redaktør, og stryke det som ikke er meg. Det tar tid. Men det er langt mindre tid enn en tom side, og en mye lavere terskel enn en pipeline som avviser en artikkel fordi beskrivelsen er ti tegn for kort.

Denne artikkelen er laget på den måten.
