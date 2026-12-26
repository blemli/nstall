---
name: nstall-item
description: Add an app to nstall or bring an existing one up to date - find or create its wikidata item, merge duplicates, fill in statements with references, write the descriptions by wikidata's rules in every nstall language, add the developer with a place for the map, check every installer for a package id and pin them in apps.yml. Reads the item history first so nothing gets reverted or deleted. Use for /nstall-item, "add <app> to nstall", "neue app", "update the wikidata item of <app>".
---

# nstall-item

*One app, done properly: wikidata first, apps.yml last.*

`/nstall-item <name | Q-id | website>` - a new app, or an existing one to bring up to date.

Wikidata is the database. apps.yml only keeps the qid, the pinned package ids and what wikidata cannot say.
Edit wikidata without asking. Ask only where a rule below says so. Say afterwards what was edited.

## Languages

- en
- de

Every label, description and alias rule below applies to each language in this list. A new language: add it here, and add its description rules under "Description rules".

## Steps

1. Find the item (see "Duplicates"). None: create it (see "New item").
2. Read the history of the item and of every item you are about to touch (see "History").
3. Fill in the statements (see "Statements").
4. Write label, description and aliases in every language (see "Description rules").
5. Add the developer and its place (see "Developer").
6. Work out what it costs (see "Free, freemium, paid").
7. Check every installer and put the ids on wikidata (see "Installers").
8. Go through "Ready for apps.yml". Anything open: stop here and report, no apps.yml entry.
9. Write the apps.yml entry (see "apps.yml").
10. Read everything back from wikidata, then report: what changed, what was left alone and why, what is open.

## Duplicates

- Search before anything else: by name, by alias, by website (P856), by repository (P1324), by each package id (`haswbstatement:P4655=org.example.App`).
- Same thing twice: merge the newer item into the older one (lower Q-number), with `wbmergeitems`.
- Merge only what is the same thing. Not the same: the app and its company, the app and its web service, the desktop app and the mobile app, a fork and its origin, the app and its file format.
- Not sure: do not merge. Link them with "said to be the same as" (P460) or "different from" (P1889) and report it.
- Check both histories first: a merge that was undone once is not done again.
- Check the deletion log for the name. An item for this app was deleted before: do not recreate it, report why it was deleted.

## New item

Wikidata deletes items that are not notable. An item survives when it:

- is one clearly identifiable thing,
- has serious public sources: official website, source repository, entries in package registries,
- carries those as statements with references, from the first edit on.

So:

- Create the item with labels, descriptions, P31, website and at least two external ids in one edit.
- Edit summary says what it is and where the data comes from.
- No items for things that are unreleased, private, or only exist on one person's machine.
- An app by the user themself (conflict of interest): ask before creating.

## History

Read it in the logged-in browser tab, anonymous requests get rate-limited. `action=query&prop=revisions&rvprop=ids|timestamp|user|comment|tags&rvlimit=500`, all pages.

- Find who set the current text and when. `wbsetdescription` comments carry the text, `wbeditentity` comments only the languages.
- Set in the last 12 months by an active editor: leave it, unless it breaks a rule below. Then keep their order and words and change as little as possible.
- A wording that was reverted before is never added again.
- A statement someone removed is not added again, unless the source proves it. Then the source goes into the reference and the summary.
- Text imported from Wikipedia by a bot (Pi bot, Shortdesc helper) is the Wikipedia short description: leave it.
- Labels that equal the `mul` label get removed by other editors: set the name once as `mul`, add a language label only where the name differs.
- A statement by someone else that is wrong: remove it only when the source itself settles it, with the evidence in the summary. Otherwise leave it and report.
- Every edit has a summary that names the rule or the source.

## Statements

Each with a reference: reference URL (P854) and retrieved (P813). Ids need none.

- P31 instance of: the most specific class that fits (text editor, web browser, mobile app), plus "free software" (Q341) only when the license is free
- P178 developer
- P856 official website. Always. The maker's own address for this app, https, not a store page, not the repository when there is a real site. Several: the current one preferred
- P1324 source code repository, only for open source
- P275 license. Proprietary: "proprietary license" (Q3238057)
- P495 country of origin
- P306 operating system
- P8972 small logo or icon, P154 logo. Only files that are on Commons. Nothing free there: `icon:` in apps.yml
- P9618 AlternativeTo id
- P750 distributed by GitHub (Q364) with the releases address as URL (P2699), for an app no registry carries
- the installer ids, see "Installers"
- no invented slogans. P1451 (motto text, one value per language) only for one the maker really uses, with a reference. Funny ones go to `slogan:` in apps.yml

## Description rules

From https://www.wikidata.org/wiki/Help:Description, condensed.

All languages:

- a short phrase that tells this item apart from others with the same name. Not a sentence, not a definition
- starts with what it is: the class from P31
- from specific to general
- lowercase first letter, unless it is a proper noun
- no article at the start
- no full stop at the end
- does not repeat the label
- neutral: no "best", "lightweight", "powerful", "secure", "modern", "powered by"
- nothing that will change: no "current", "new", "latest", no version, no price, no user numbers
- nothing controversial
- label plus description must be unique on wikidata

English:

- 2 to 12 words. One word is too vague
- commas where English wants them. Serial comma or not: keep what the first writer chose

German:

- 2 to 10 words
- compounds written the German way: "Navigations-App", "Open-Source-Software", never "Navigations App"
- nouns capitalised, the first word not, unless it is a noun

nstall's own pattern, so all apps read alike:

- [license trait] [type of software] [one thing that sets it apart]
- license trait only where it defines the app: "free and open-source" / "freier und quelloffener", "open-source" / "quelloffener", "proprietary" / "proprietärer". Checked against P275
- the distinguishing part: the platform ("for macOS"), the maker ("by Mozilla"), the protocol or ecosystem ("for the Matrix protocol"), the origin ("community fork of Organic Maps")
- every language says the same thing
- examples: "free and open-source file archiver" / "freies und quelloffenes Packprogramm", "proprietary Markdown editor with live preview" / "proprietärer Markdown-Editor mit Live-Vorschau"

Aliases: other real names only (old names, abbreviations, the package name people type). No descriptions, no misspellings.

## Developer

The map and the flag come from the developer's place.

- Find the developer's item, or create it by "New item". A person: "human" (Q5). A company: "business" (Q4830453) or the more exact class.
- A single person without an item: create one only when they are publicly known as the maker (name on the site or the repository). Otherwise no developer item, country of origin on the app is enough.
- Label and description in every language. A person: "[nationality] software developer". A company: "[nationality] software company".
- Link it from the app with P178. Several developers: all of them, the current one preferred.
- Official website (P856) on the developer too. A company always has one. A person: only their own site, not a social media profile.
- Give it a place, the most exact one that is publicly sourced:
  - company or organisation: headquarters (P159), else where it was founded (P740), else country (P17)
  - a single person: no place on the person. Put country of origin (P495) on the app instead, with a reference. No residence, no address, nothing new about where they live
- The place item needs coordinates (P625). It has none: add them, or take the next bigger place.
- A place with an end date (P582) is over. Add the current one, do not delete the old one.
- No developer to be found: country of origin (P495) on the app, so it is on the map at all.
- A developer with several apps gets a short name in `devs.yml`.

## Installers

Every one of these is checked for every app. Found: pin it. Not there: leave it out. Report both.

Written as: installer - wikidata property - where to check. Every address answered on 2026-12-26.

- brew - P8443 (formula only) - `formulae.brew.sh/api/formula/<name>.json`, cask: `formulae.brew.sh/api/cask/<name>.json`. A cask is written `--cask name` and has no wikidata property
- mas - P3861 - the Mac App Store id: `itunes.apple.com/lookup?id=<id>`
- scoop - no property - `raw.githubusercontent.com/ScoopInstaller/Main/master/bucket/<name>.json`, else `.../ScoopInstaller/Extras/master/bucket/<name>.json`, then written `extras/name`
- winget - P12025 - `api.github.com/repos/microsoft/winget-pkgs/contents/manifests/<first letter, lowercase>/<Publisher>/<App>`
- choco - P10766 - `community.chocolatey.org/packages/<id>`
- msstore - P5885 - `apps.microsoft.com/detail/<id>`
- snap - P4435 - `api.snapcraft.io/v2/snaps/info/<name>?fields=confinement` with the header `Snap-Device-Series: 16`. Confinement classic: written `name --classic`
- flatpak - P4655 - `flathub.org/api/v2/appstream/<id>`
- apt - P3473 (Ubuntu package), Debian's own is P3442 - Debian: `api.ftp-master.debian.org/madison?package=<name>&f=json&s=stable`, Ubuntu: `packages.ubuntu.com/<name>`. The same name must be in both. packages.debian.org answers scripts with a challenge page, its search on packages.ubuntu.com times out
- pacman - P3454 - `archlinux.org/packages/search/json/?name=<name>`, official repositories only, not the AUR (P4162)
- dnf - P3463 - `src.fedoraproject.org/api/0/rpms/<name>`
- apk - P9045 - `pkgs.alpinelinux.org/packages?name=<name>&branch=edge`. The page answers 200 either way: read the table
- pkg - P7427 - `www.freshports.org/<category>/<port>/`, written `category/port`
- fdroid - P3597 - `f-droid.org/api/v1/packages/<id>`, main repository only
- play - P3418 - `play.google.com/store/apps/details?id=<id>`, 404 when there is none
- appstore - P3861 - the iPhone App Store id: `itunes.apple.com/lookup?id=<id>`. `resultCount` 0: there is none
- github - P750 with P2699 - `api.github.com/repos/<owner>/<repo>/releases/latest`. Written `owner/repo`, only when the releases carry files to install, and only as the last resort
- web - no property - the address, for an app that lives in the browser

Rules:

- The list is `PLATFORMS` and `PROPS` in nstall.py. A new installer there gets a line here.
- An id counts only when the registry itself shows it today, published by the maker or the distribution. Never copy an id from wikidata, a blog or memory.
- Same name, other software: not ours. Compare website and publisher.
- The id is on the registry but not on wikidata: add it to wikidata.
- Wikidata has an id the registry no longer carries: remove it there, with the evidence in the summary.
- The pinned id in apps.yml is the truth for installing. Wikidata only proposes.

## Free, freemium, paid

Decided from the maker's own pricing page, never from memory or a review.

- free: everything the app does costs nothing. Donations do not count
- freemium: usable without paying for as long as you like, some features, storage or plans cost money
- paid: not usable without paying. A trial that ends does not make it free
- a free app for a paid service (a VPN client, a paid cloud): paid
- open source with a paid hosted offer, the self-hosted one complete: free
- not sure: ask

Where it goes:

- wikidata: business model (P7936) on the app, with the pricing page as reference. freemium: "freemium" (Q1444631). paid by subscription: "subscription" (Q322948). No cost at all and not open source: P31 "freeware" (Q178285). No price (P2284): prices change
- apps.yml: `paid: freemium` or `paid: true`. nstall reads only this today, not P7936
- never "free" in the description for "costs nothing": there it means free software

## Ready for apps.yml

An app goes into apps.yml only when its wikidata item has all of this. One line open: no entry, report what is missing.

- one item, no duplicate left
- label, and a description in every language
- P31
- official website (P856)
- a company as developer (P178) whose item has a place with coordinates. A single person as developer, or none: country of origin (P495) on the app
- license (P275)
- operating system (P306)
- repository (P1324), for open source
- logo on wikidata, or none free to be had
- every installer id that has a property, checked at its registry
- business model (P7936), unless the app is simply free
- references on all of the above
- read back from wikidata after the last edit

## apps.yml

- `./nstall.py Q123` prints what wikidata proposes. Review it against the registries, then paste.
- Keep only: `qid`, `packages`, and where needed `paid` (true or freemium), `icon`, `slogan`.
- No title, website, source or developer there when wikidata can hold it.
- Key: the name people type, lowercase.

## How to edit

- Through the logged-in Chrome tab on wikidata.org with the page's own `mw.Api`.
- One `wbeditentity` per item, with `maxlag: 5`, five seconds apart. Refused for lag: wait and retry, do not drop maxlag for more than a handful.
- Before writing a text, read the current one again and write only when it is still what you saw.
- Read everything back at the end.
