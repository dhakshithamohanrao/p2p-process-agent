# Vorschlag: Erst klären, welche Rechnungen wirklich zu spät sind, dann dort handeln

*Für die Leitung Einkauf und die Leitung Kreditorenbuchhaltung. [English version](proposal_en.md)*

## Empfehlung

1. **Die echten Zahlungsziele und Fälligkeiten in die Daten aufnehmen.** Heute kann niemand sagen, welche
   Rechnungen zu spät sind.
2. **Die Montagsliste acht Wochen lang testen.** Sie nennt 50 offene Rechnungen, die geprüft werden sollten.
3. **Keinen zweiten Zahllauf einführen, nur um schneller zu werden.** Er würde weniger als zwei Tage sparen.

## Problem

Bei der Hälfte aller Rechnungen dauert es mehr als 45 Tage von der Buchung bis zum Ausgleich (Mai und Juni
2018). Wie viele davon zu spät sind, ist nicht bekannt, weil die Systemdaten keine Fälligkeiten enthalten.

## Belege

- Der Lieferant erklärt rund 66 % der Unterschiede in der Wartezeit. Das spricht für vereinbarte Ziele und
  Gewohnheiten, nicht für langsame Arbeit.
- Rechnungen mit Zahlsperre werden 8,8 Tage später ausgeglichen. Im Vergleich mit Rechnungen desselben
  Lieferanten und Monats sind es 3,4 Tage, mit einem Intervall von 0,7 bis 6,8. Sperren sind also weniger
  wichtig, als es scheint.
- Rund 75 % der Ausgleiche werden an einem Donnerstag gebucht.

| Mögliche Änderung | Simulierte Ersparnis je Position |
|---|---:|
| Zweiter Zahllauf pro Woche | 1,6 bis 1,7 Tage |
| Zahlsperren innerhalb von zwei Tagen lösen | 1,0 bis 2,9 Tage, eher zu hoch geschätzt |
| Beides | 2,7 bis 4,6 Tage |

## Die Änderung

**Woche 1 bis 2:** Zahlungsziele und Fälligkeiten exportieren und mit den offenen Rechnungen verbinden.
**Woche 3 bis 10:** Jeden Montag prüft eine Person die 50 Rechnungen auf der Liste und notiert jeweils:
hilfreich, nicht hilfreich oder schon bekannt.

In einem Test mit 19 vergangenen Wochen blieben 27 der 50 Rechnungen auf der Liste wirklich hängen, bei einer
zufälligen Liste nur 14. Maschinelles Lernen war nicht eindeutig besser. Deshalb nutzt die Liste eine einfache
Regel: die nächste Frist zuerst.

## Risiken

- Etwa 23 von 50 Warnungen sind falsch. Kostet das mehr Zeit, als es spart, wird der Test beendet.
- Früher zu zahlen ist nicht immer besser, weil das Geld dann früher abfließt.
- Die Liste betrifft Rechnungen. Sie darf nicht zur Beurteilung von Beschäftigten dienen. Der Betriebsrat
  sollte vorher eingebunden werden.
- Alle Ergebnisse stammen aus einem Unternehmen und einem Jahr, 2018.

## Woran man den Erfolg misst

| Kennzahl | Heute | Ziel |
|---|---|---|
| Rechnungen mit bekannter Fälligkeit | keine in den Daten | mindestens 95 % nach Woche 2 |
| Als hilfreich markierte Warnungen | nicht gemessen | mindestens 25 von 50 |
| Rechnungen über der echten Fälligkeit | nicht bekannt | erste Messung in Woche 2, danach weniger bis Woche 10 |

Verglichen werden Lieferanten auf der Liste mit ähnlichen Lieferanten, die nicht darauf stehen. Sonst sähe
ein ruhiger Monat wie ein Erfolg aus.

**Nötige Entscheidung:** Darf der Einkauf die Zahlungsziele nutzen, und wer prüft montags die Liste?

*Wartezeiten und Anteile sind je Bestellposition gezählt, weil das Protokoll keine Rechnungsnummern enthält. Es werden keine Einsparungen in Euro genannt, weil die Geldwerte in den Daten verfremdet sind.*
