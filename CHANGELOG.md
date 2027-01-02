# Changelog

## 0.7.170

- Edit › Print size: Free, beside the size buttons. Type a width and height in inches (0.5 to 12; 1x1, 1.5x1.5…) and
  the frame takes that shape. Everything else is as for the buttons: 600 DPI, White border (taken off the picture),
  Date. It's exactly the inches typed, except that a size with a button (2x2) is the button's. The copy is named
  "<photo> - 1.5x1.5 Border.jpg", and the last size typed is remembered.

## 0.7.169

- Edit › Fill and Text: Photo ▾ (to take colours from a photo) can open Media Manager's own folders too. From Media
  Manager lists what's under Photos in the Folders list (label folders, Project Life, Card library, saved filters…);
  the one you choose opens in a window with a search box. Click a photo to show it beside the card, and another to try
  its colours instead. From a file… is the Windows window, as before.

## 0.7.168

- Insert: a picture put on a card can have a drop shadow. Choose the picture and press Shadow (in Edit, next to
  Remove; in Fill, under "Pictures on this card"), then set its Size and Darkness. It follows the picture's own shape
  (a sticker's see-through parts cast none) and falls down and to the right. Each picture has its own; a new one
  starts without, and Shadow starts with the Size and Darkness you used last.
- Right-click anything under Photos in the Folders list › Pop out: it opens in a window of its own, so you can look at
  it while the main window shows something else. It has a search box; double-click a picture to see it larger, or drag
  it onto a card in Edit or Fill. Several can be open. It's only for looking: nothing is tagged, moved or deleted
  there, and a picture dragged from it onto a folder isn't moved. Card library pops out with every card, whatever its
  Filter says.
- The Note button is always on Photos' top bar, not only in Card library. It's on when the selected picture is a card,
  or a copy of one (Print size's, "- journaled", "- edited"), in any folder or label view; grey otherwise. A copy is
  found by its name, so one you renamed isn't.
- The tests no longer see the PC's own OneDrive folder.

## 0.7.167

- Bug 60: a Print size copy of a card made before 0.7.165 (e.g. "IACB Ups Downs journaling (2) - 6x4 No.jpg") still
  had the card's colour label, so Project Life hid it, and it couldn't be picked there to clear it. Once the cards
  are read, those copies' labels are taken off and they show. The cards themselves and photos' copies keep theirs.

## 0.7.166

- Setting up (or editing) a label as a folder has a "Hide these photos in Project Life" tick box. Untick it for a
  label that's just a marker: its photos then show in the Project Life folder, its weeks and Layouts. Ticked (and
  every label folder you already have) keeps them out, as before. A label with no folder stays hidden too.

## 0.7.165

- Card library's Filter: click a chip twice to leave out the cards whose ONLY value it is. For example, click
  christmas twice and the christmas-only cards are hidden, while christmas + winter still shows. The chip turns red
  ("✕ only christmas") and the card lists it under "Leaving out:" at its foot; its ✕, a third click or Clear brings
  them back. It works on every chip card and in Insert's card picker, and it stays when you match another week.
- Print size and Edit copies made from Card library cards no longer take the card's colour label, so they show in
  Project Life. (A copy made before this keeps its label: clear it with Labels › None.) Photos' copies keep theirs.
- The Story tab's long labels can never be wider than the panel (they could for a moment).

## 0.7.164

- **Bug 59, again:** Fill's "Photos to choose from" was still empty. Its pictures now come from the grid's own
  thumbnails (or the grid's thumbnail cache), the strip is laid out again once shown and as pictures arrive, and
  what happens is noted in fill.log (in Media Manager's cache folder), since the cause hasn't been found.

## 0.7.163

- **Bug 59:** Fill a Photo Template could open with an empty "Photos to choose from" strip. The Fill view read the
  grid's selection again when it opened; if that selection had gone in the meantime, it had no photos. It now uses the
  photos the Templates tab counted ("Fill with the N selected").

## 0.7.162

- Insert can now pick from your Card library. In Edit, Insert (or the I key) opens an "Insert from Card library"
  window: your cards with the same filters (Match a week, Type, Themes, Colors…), search and sort. It opens on the
  photo's own week. Double-click a card, press Insert, or drag it onto the photo; the window stays open for more.
  "From a file…" is still there. The Fill window's ＋ Insert works the same way.
- The Insert tool's "Add picture" button has a ▾ menu: From Card library…, From a file…, and the last pictures you
  inserted.
- The picker keeps its own filter choices; the Card library's are left as they are. Your card pictures are only
  read, never changed.

## 0.7.161

- Photo Templates: a PSD layer whose name has "clipping mask" is a photo spot, like one named "photo" (the user's
  request: her templates' photo layers are named so, e.g. Sound Waves (3)). Test: test_psd_photo_spots_and_the_two_tabs.

## 0.7.160 (phone 0.1.51)

- A keyword typed in Details › Keywords goes on the photos only; it's no longer added to the keyword set you're on
  (the user's request). It shows under Other keywords; right-click it › Add "…" to this set to keep it. A spelling
  already in a set is used. The phone's + Add does the same (nothing added to the set). Test:
  test_keyword_buttons_toggle_and_typed_keywords.

## 0.7.159

- Match a week lights the Type chips it matches (filler, journaling, sticker, stamp; papers aren't matched), so you
  can see everything it's choosing (the user's request). A Type already chosen stays; No week puts Type back too.
  Test: test_match_a_week.

## 0.7.158

- Print sheet's sliders start at brightness +24, contrast +9 and saturation +6 for every photo, each time the window
  opens (the user's request). Changes for one sheet aren't remembered for the next any more. A saved sheet printed again
  still starts at 0: its colour is in it already. Test: test_sliders_start_at_the_users_numbers_every_time.

## 0.7.157

- New: **Match a week**, the first card in Card library's Filter (the user's request and approved mock-up). Choose a
  scrapbook week and it picks Themes (from that week's dates and daily notes) and Colors (from its photos), then shows
  the cards that go with both, grouped by Type, best match first. Stamps match by theme only; papers are left out
  unless Type asks for them. Its chips and the ones in the Themes and Colors cards always agree. "No week" puts back
  the chips, group and sort from before. Christmas is December 15–26 only. The panel keeps its width and no note is
  changed. Tests: test_week_match.py.

## 0.7.156

- New: a **Story** tab beside Details and Layouts (the user's request and approved mock-up). The selected photo's
  scrapbook week from the daily notes, one card per date: activities and places, what you wrote (long entries end in
  "more"), and what you watched, read or played. The most steps show once, on their day. It only shows: nothing is
  written for you, and no note is changed. Chores, listening to music, self-care and medicine are left out. The panel
  keeps its width. Tests: test_story.py.

## 0.7.155

- Music's Trim window has its own Volume slider (the user: it played at full volume and was very loud). It starts at
  Music's player volume each time, uses the player's curve, and changes the preview live. Test: test_trim_window,
  test_trim_from_music.

## 0.7.154

- **Bug 57:** Status: fixed (not tried on Windows here). Right-click › Open with… showed nothing. Cause: rundll32's
  OpenAs_RunDLL, which often shows nothing on Windows 11. Fix: Windows' own SHOpenWithDialog (the list, then the file
  opens in the program picked); rundll32 only if that fails (winshell.open_with, used by open_with.py too).
- **Bug 58:** Status: fixed. Edit's Text tool: the arrows didn't nudge the text box. Cause: after the Text bar's
  font, size or line spacing was changed, the keyboard stayed in that box, so the arrows went there. Fix: the
  keyboard goes back to the text box after each such change. Test: test_edit_view_fill_text_and_save_a_copy.
- New pictures in Project Life (and its folders) go into the Print sheet basket by themselves (the user's request;
  new ones only, their choice; saved sheets left out): new_prints.py. Tests: test_new_prints_*.

## 0.7.153

- Photos (approved mock-up): ⚙ › Show under photos is chosen for each folder and view (Camera Roll, Project Life,
  label views, Card library, saved filters, the Library…). New: the name can be off, and Location and Label lines.
  "Use these in every folder" and "Back to the usual". Test: test_under_photos_for_each_folder.
- Every part (approved mock-up): ⚙ › Customize top bar… (or right-click the bar): what's on it, the order (drag),
  separators and spaces, each item as icon and text / icon only / text only, its text; Reset to the usual bar.
  Keyboard shortcuts keep working off the bar; Settings can't be taken off. Test: test_customize_a_bar.

## Phone 0.1.50

- OneDrive's Camera Roll (and each year/month folder in it) shows the photos in all its subfolders too, like the PC
  (0.7.152, the user's rule); the folder counts include them; every year folder is listed.

## 0.7.152

- Camera Roll (and any folder inside it) always shows the photos in its subfolders too, whatever it's grouped by
  (the user's rule); its count in the Folders list includes them. Other folders unchanged (subfolders only when
  grouped by Subfolder). Test: test_camera_roll_always_shows_its_subfolders.

## 0.7.151

- **Bug 56:** Status: fixed. Cards labelled red came and went in December Daily, or sat in "No date taken". Cause: a
  label view looks for its photos only in Camera Roll and Project Life, so it never found cards; they showed only when
  still loaded from Card library, dated by the picture (none) instead of their note. Fix: a label view also lists the
  cards with its label (CardLibrary.labelled_files), and a labelled card's details always come from its note (its
  Date, its label), even when a read of the picture is remembered; an open label view takes them in once the card
  notes are read. Test: test_labelled_cards_in_december_daily.
- December Daily's day boxes leave room for the grid's scrollbar (it covered day 31's box, the user's screenshot).

## 0.7.150

- Card library (the user's request): a Note button on Photos' top bar, right after Open, shown only while Card
  library is open. It opens the selected card's note (the .md, not the picture) in Obsidian.
- Test: test_cards_sorted_and_grouped_by_their_notes (Note after Open, the obsidian:// link, hidden after leaving).

## 0.7.149

- Card library: the Sort and Group boxes say "Card size" for the size in the card's note. Photos' own "Size" (the
  file's size in bytes) was beside it under the same name, and sorting by it mixed square and 3x4 cards.
- Colour labels on cards (the user's request): a colour label (and Labels' None) is now the one change allowed on a
  picture in the notes' Images folder. Nothing else is ever written there (no keywords, dates, Star, renames, moves,
  edits). Card library shows the label at once: it's noted in media.card_labels by the picture's name.
- Test: test_nothing_in_the_vault_is_ever_changed (labels allowed, everything else still refused),
  test_cards_sorted_and_grouped_by_their_notes (no two Sort entries share a name).

## 0.7.148

- Print sheet (the user's request: two sheets with different sliders looked the same on paper): checked — every
  slider does change the printed sheet (render → to_printer), but gently. Each notch now counts double
  (print_sheet.STRENGTH = 2: a slider's ±50 = Edit's strongest ±100); Brightness runs −50…+50 like the others. The
  starting brightness is 11 (was 21), so an untouched photo prints as before.
- Test: test_sliders_change_the_printed_sheet.

## 0.7.147

- **Bug 55:** Status: fixed. The Edit panel stayed open under Folders with the photo grid showing (the user saw it in
  December Daily). Cause: the grid came back while Edit still counted itself open (the exact way wasn't found here),
  and a window layout saved like that would show the panel again at the next start. Fix: whenever the grid shows,
  Edit (and Combine) are closed properly — their panel hidden, Folders back; at start both panels are hidden.
  Test: test_edit_panel_goes_with_the_grid, test_edit_panel_not_back_at_start.

## 0.7.146

- Print sheet (the user's approved mock-up): the slider card is "Adjustments": Brightness, Contrast, Saturation (new),
  Warmth, Tint; no icon on Brightness, no words under the sliders (they're the tooltips), more room between them.
  Saturation is kept per photo like the others (older four-value settings still read).
- Edit (the user's approved mock-up): the sliders in cards like the Print sheet's: Light & colour (Brightness,
  Shadows, Highlights, Contrast, Saturation, Warmth, Tint; Pick white and Same as last edit at its foot), Detail,
  Saturation by colour; one line per slider, no words under them. "Blue ↔ Yellow" / "Green ↔ Red" are now Warmth /
  Tint; Saturation is the old "All colours".
- Test: test_adjustments_order_and_saturation.

## 0.7.145

- Print sheet: the small colour notes on a photo ("☀ 20 · warmer", on screen only, never printed) are white on a dark
  rounded backing, so they show on light photos too (they were plain white).

## 0.7.144

- Re-printing a saved Print sheet opens the Print sheet window (the user's request), not the printer straight away:
  the sheet as it was saved, with Colour for printing (starting at 0: its colour is in it already), the printer
  profile, Colours to check and Print. Nothing to arrange or save; ◀ ▶ when several saved sheets are selected.
  Test: test_a_saved_sheet_prints_again_as_it_is.

## 0.7.143

- **Bug 54:** Edit saved a copy of photos it should have saved over.
  - Status: fixed.
  - Cause: any photo anywhere under the Obsidian card notes folder was treated as an untouched card, not only the
    cards in its Images folder.
  - Fix: Edit follows the user's rules. An edit is saved over the photo (Camera Roll, Project Life, year folders).
    Text or a picture added to a photo = a copy in Project Life, like Print size. A card in the Images folder is
    never changed: its edit is a copy in Project Life; Print size and text/pictures on it go to Project Life too.
  - Test: test_where_edits_are_saved.
- A saved Print sheet that was renamed prints again as it is: Print knows a saved sheet by its size (a whole page)
  as well as by its name. Test: test_a_renamed_saved_sheet_still_prints_again.

## 0.7.142

- **Bug 53 (still open):** Project Life can still open grouped wrongly, then regroup a couple of seconds later.
  - Status: not fixed yet; it doesn't happen on the test PC.
  - Cause: not known yet.
  - Fix: none yet. For 20 seconds after a Photos folder opens, the app now writes what happens to
    `%LOCALAPPDATA%\MediaManager\open.log`: which photos' dates were already known (and why the others weren't),
    each regroup, and each photo whose date or label changed when its tags were read. Nothing else changes.
  - Test: test_open_log_notes_what_happens.

## 0.7.141

- **Bug 53:** a folder (e.g. Project Life) could open grouped wrongly, then regroup a couple of seconds later.
  - Status: fixed (one cause found; tell us if it still happens).
  - Cause: dates the app makes up without reading a file (the Library's online-only photos, dated by their name;
    Card library's cards, dated by their note) were kept as if read from the file. A print copy's name has the
    photo's date, not the week it was printed for, so the folder opened grouped by the wrong dates until the real
    ones were read.
  - Fix: those stand-in dates are never kept, and any kept by older versions are ignored. A folder opens grouped
    by the dates last read from its files; they're still read again in the background in case something changed.
  - Test: test_a_folder_opens_grouped_by_what_was_read.

## 0.7.140

- **Bug 52:** Print size said "The print copy wasn't saved: This card lives in your Obsidian vault" for a Camera
  Roll photo.
  - Status: fixed.
  - Cause: it checked the copy's folder (your print folder) against the whole Obsidian card notes folder, and
    refused a new copy there as if it were changing a card.
  - Fix: only the notes' Images folder (the untouched cards) is protected, and a copy (Print size, Edit's copy of
    a card) is always saved under a free name, never over a file that's there. The original is never touched.
  - Test: test_nothing_in_the_vault_is_ever_changed.

## 0.7.139

- Card library: Sort and Group by Type, Size, Colors, Themes, Brand or Kit (in the Sort and Group boxes while Card
  library is shown). A card is in every group its note gives it: a blue and white card is under White and Blue.
  Groups follow the Filter's order (Themes A to Z); folding one group leaves the card showing in its others.

## 0.7.138

- Card library's Filter is a card per property: Type, Size, Colors, Themes, Project, and Brand & Kit together.
  Each card has its own Clear while something in it is chosen.
- Chips no card has aren't shown. Themes are A to Z, with n/a last.

## 0.7.137

- **Bug 51:** Card library's Colors and Themes chips had duplicates ("christmas, disney", "yellow, orange"…).
  - Status: fixed.
  - Cause: a note with several values on one line (`Themes: christmas, disney`) was read as one value, and an odd
    pasted space showed as "yellow,â orange".
  - Fix: Type, Size, Colors and Themes values are split at commas and odd spaces cleaned, so each counts under your
    own chips only. The notes are read again once.
  - Test: test_comma_lists_are_separate_values.

## 0.7.136

- The Layouts tab's "Week N from Obsidian" card is gone (your finished cards are already in the week).

## 0.7.135

- The Layouts tab no longer counts Card library's cards as Project Life prints (it showed thousands "Waiting").

## 0.7.134

- Card library: the Filter is in the right-hand panel, in the Layouts tab's place (Details | Filter) while Card library
  is shown.
- Its chips are your Meta Bind options, one chip each (Type, Size, Colors, Themes, in your order; ones no card has
  are greyed). A chip finds every card with ANY of its terms, like a Base's "contains": "animals & insects" finds
  a Theme with animals or insects ("animals", "insects / garden"…).
- Cards whose note is tagged #archive aren't shown.
- No "Planned cards" entry: finished cards are in Project Life's weeks and December Daily's days.

## 0.7.133

- Cards from Obsidian: two new entries under Photos in the Folders list.
  - **Card library**: every card that has a note in your vault's Hobbies › Digital Craft Supplies, shown from its
    Image property. A Filter card under the Folders list has chips made from your notes' own values (Type, Size,
    Colors, Project, Themes) and Brand/Kit drop-downs; the top bar's search looks in the notes too.
  - **Planned cards**: the cards whose note has a Project and a Date, grouped by week.
  - The Layouts tab shows "Week N from Obsidian" (December Daily: the day) for the shown album; double-click one
    to edit it.
  - Edit, Fill, the Print basket and Details work on cards like on any photo. Only the notes' properties are read,
    in the background, and kept so later starts read only changed notes. Notes only in OneDrive are skipped.
  - Nothing in your card notes folder (and its Images) is ever changed: no saving over, renaming, moving, deleting,
    tagging or new files there. Edit's Save on a card makes a copy in your Project Life (print) folder; Print size
    works as before.

## 0.7.132

- People: the list of names is sorted A to Z (ignoring capitals).

## 0.7.131

- **Bug 50:** Status: fixed. Cause: since 0.7.128, People read every note in the Obsidian vault on the window's own thread 2 seconds after start; notes kept only in OneDrive had to download first, so the app stopped responding. Fix: the vault is read in the background with the suggestions; notes only in OneDrive, notes over 512 KB and folders of over 20,000 notes are skipped. Only the vault's Reference\\People folder is read (the whole vault if it isn't there). Test: test_vault_is_never_read_on_the_window_thread.

## 0.7.130

- Photos › Details › Date taken: the two grey lines under the date (the date in words, and what you typed read back) are gone; "Can't read that date" still shows when needed.

## 0.7.129

- Music › ⚙ › Obsidian song notes…: turn it on and every song you Keep gets a note in your Obsidian vault, made from a template note you pick ({{title}}, {{artist}}, {{album}}, {{year}}, {{rating}}, {{obsidian_tags}}, {{lyrics}}… filled in). A note that's already there is never changed.

## 0.7.128

- December Daily: the day boxes stretch across the whole width (same height), with a little extra space after each album week, worked out for each year.
- People: every note in your Obsidian vault (Documents\\Dashboard) tagged #people is added to the People list by its file name in lower case. Someone you remove from People isn't added back.

## 0.7.127

- People: right-click a name › Remove … from People (asks first). Their keyword stays in your photos; ＋ Learn someone else brings them back.

## 0.7.126

- Print sheet: Close, Save sheet, Next sheet and Print (accent colour) sit at the bottom right like Edit's buttons; the side panel is cards like Details (On this sheet, Colour for printing, Colours to check, Waiting); the printer profile's first choice is just "None"; the "One sheet · N waiting" and "Only the print changes…" lines are gone.

## 0.7.125

- Print sheet: after a sheet is printed (or saved) with photos still waiting, ▶ Next sheet (N waiting) puts the waiting photos on a new sheet, ready to print.

## 0.7.124

- Layouts tab: a December Daily day is written short ("Dec 20"; June and July whole), so "Dec 20's prints and cards" fits on one line.

## 0.7.123

- Switching sections no longer makes Details (or Folders) shrink and jump back: they keep their width while the
  switch is laid out.

## 0.7.122

- One accent colour, #4a9e98, for every blue button, selection and accent (was blue).
- Details is the same width in Photos and Music: switching no longer shifts it (dragging either sets both).
- Music's Details: no song file name line at the top.
- Music's Review list (table layout): an empty tag cell is shaded yellow, so missing tags show at a glance.
- Column widths are remembered in every table as soon as a column is dragged (Movies & TV and Books never kept
  them; Music only when it closed normally), and the last column (Music's Plays) never grows past the table's edge,
  so no sideways scroll bar.

## 0.7.121

- Settings from another PC: a PC that started syncing before the other PC's settings reached it through OneDrive
  never took them (both counted as equally old). Now the first time a PC meets another PC's settings it takes them
  (a PC never set up: without asking) or asks.
- Tray › Use settings from another PC…: everything from that PC (folders, keyword sets, panels…), after a restart.
- Panels now follow between PCs too; only the window's place and size, volumes and printers stay each PC's own.
- Music's Settings box no longer pops up at start and blocks Media Manager when Music has no folders: Music says
  where to choose them. Folders a PC doesn't have (an external drive) simply show empty.

## 0.7.120

- Check for updates: when GitHub's API turns the check away (it limits how often one network may ask) or fails,
  the ordinary release page is asked instead; when both fail, the message says why.

## 0.7.119

- Settings are shared by every PC through OneDrive: folders, keyword sets, rename patterns and the rest are set up
  once. Each PC keeps its own copy in OneDrive (Documents › Phone › Media Manager › PC settings › <PC name>); at start,
  each setting changed later on another PC is taken (the later change wins, setting by setting). Window sizes,
  docks, volumes, printers and program paths stay each PC's own. Paths inside OneDrive work on every PC. The first
  time a PC finds another PC's settings it asks: use them, or keep its own. When another PC changes something while
  this one runs, a note by the clock offers a restart to use it.
- No more "New videos" / "New books" notes by the clock: the Folders list's highlight is enough.

## 0.7.118

- Layouts: the Spread card's Planned/Missing line always stays on one line.

## 0.7.117

- Photos: Filter › Save as a folder… (and the Folders list's right-click › Save the current filter as a folder…)
  saves what's shown — the folder (or the Library), its Filter and the search words — as its own entry in the
  Folders list, like Music's saved searches. Right-click it: Rename…, Use the current filter (while it's shown),
  Remove from the list. The folder it came from goes back to showing everything.

## 0.7.116

One look in every section (your approved mock-ups A–L):
- Folders and Details: the same cards, 8 px from the edges and 10 px apart. Folders' section names are bold
  ("Photos & Videos"), the counts sit on the right, and every panel title is bold and the same size.
- Folders keeps one width in every section (the width you drag it to).
- Music: the Tags panel is now Details, in cards — Tags (Standard / Extra / Other as a switch), Rating, Lyrics —
  with Undo changes and a blue Save at the bottom right. The album art is in a card with line-icon buttons.
- Movies & TV: the player has Music's ⏮ ▶ ⏭ controls (previous / next video). Movies and Books' status bars say
  what's selected and how many on the left, and anything being done on the right.
- Photos: Details | Layouts is a switch at the top of the panel (it was two tabs at the bottom), and Layouts is in
  cards: Week, Spread, Waiting, the week's cards, Pages and Photo Templates, with Fill at the bottom right.
- Folders list: right-click any folder › Rename… to give it another name in the list (the folder itself
  isn't renamed; leave it empty to go back to its own name).

## 0.7.115

- Music: the Library check-up (and Review counts) are gone from the Selected panel; the album art and its buttons stay.

## 0.7.114

- Top bars: the divider lines between groups show again in every section (they were there, but drawn blank).
- Movies & TV: List / Posters moved into a View drop-down on the far right (like Music's), which also has
  Sort by (Name, Folder, Size, Plex name) and Reverse order. Each folder keeps its own view and sort.
  Folders start sorted by Name, A–Z.

## 0.7.113

- Movies & TV: a Posters view (List / Posters in the top bar; List stays the default, each folder remembers its
  choice). Posters are the picture files Plex reads beside a video ("<name>-poster.jpg", "<name>.jpg", or the
  folder's poster.jpg / folder.jpg when the movie has a folder of its own; TV: the season's or show's poster),
  else a frame from the video. "Title (Year)" under each.
- Shift+P opens the player as its own page, like Photos' Preview: ← → previous / next, Shift+P or Esc goes back.
  Double-click (or Enter) on a poster opens it there and plays.

## 0.7.112

- Movies & TV: the Name column drag-resizes now (every column does; the last one fills the rest).
- Details: the buttons' new shape no longer makes the panel wider on Windows (0.7.111's build failed on this;
  "From name"'s box can shrink a little more).

## 0.7.111

- Details: every button has the same rounded shape and size, grey or blue (on Windows, the grey ones looked different from the blue ones).
- Details: no "Move to…" button (the top bar's Move does the same).

## 0.7.110

- Top bars in your order. Photos: View, Edit, Convert, Open | Combine, QR code, Steam | People | Print. Music: Convert, Volume, Trim | Keep. Movies & TV: Rename for Plex | Play. Books: Rename by pattern (Open is off the bar; Enter or a double-click still opens a book).
- In every part, the small shared icons (Rename, Move, Delete, Show in Explorer) and everything after them sit over on the right.

## 0.7.109

- Photos' status bar, bottom right, shows how far tag reading has got: "Reading tags… 12,400 of 32,104", then "All tags read" (and how many online-only photos weren't read). Wait for it before renaming a keyword.
- Details: Set, Set from name and From GPS are blue, like Rename.

## 0.7.108

- Rename a keyword everywhere: right-click a keyword in Details › Keywords (a button or an "Other keywords" chip) › "Rename “…” everywhere…". It finds every photo with it that Media Manager has read, in any folder, and saves the new name into them in the background (Stop stops it). It says how many photos haven't been read yet, which won't change.
- Renaming to a keyword that already exists merges the two.
- Your keyword sets (and the phone's, at its next sync) and People follow the new name: the person keeps what People learned about them.

## 0.7.107

- Details: every section is a card, with its title on the left and a short summary on the right ("none", "2 on this photo", "not set", "1 file"). The cards no longer fold up.
- Date taken, Location and Rename have their labels on the left. Date taken and Rename show a line (a short list for several files) where the little tables were.
- Location: the saved places are on top, the last one used first.
- Rename: "Move to…" sits on the left of the last row and the blue "Rename N files" button on the right.
- Folders: each part (Photos & Videos, Music, Movies & TV, Books) is a card holding its folders.

## 0.7.106

- Bug 49: clicking a keyword did nothing while a big folder (the Library) was still reading its tags: the click waited behind all of that reading. Saving now goes first.
- The tags read so far are kept every minute, so closing Media Manager half way through reading a big folder no longer loses that work.

## 0.7.105

- Photos' search box ("Search…") finds keywords too: every word you type is in the photo's name or one of its keywords.
- People: right-click a person › "Choose their face again…" forgets the face you showed for them and opens "Show me" again (your ✓ Yes / ✕ No answers are kept).

## 0.7.104

- Bug 48: clicking a big Library (32,000 photos) froze Media Manager for about a minute (it could only be closed in Task Manager). Laying out the grid asked for every photo's thumbnail at once; now only the photos on screen are asked for.

## 0.7.103

- Bug 47: in a big Library (32,000 photos) with the years folded, some years were missing or drawn on top of each other, and opening one froze. The grid is now laid out in one pass.

## 0.7.102

- People: "Show me <person>" for someone who's never alone in a photo. Click their face in a group photo (or drag a box around a face that wasn't found) and press "This is <person>": People then looks for them everywhere. "Pick a photo…" for a photo without their keyword (it gets the keyword).
- People now also learns from every ✓ Yes.

## 0.7.101

- Bug 46: a big Photos folder (the Library with 40,000 photos) no longer flashes for minutes while its tags are read: the grid is rebuilt every few seconds and once at the end, not after every 100 photos.

## 0.7.100

- Folders list: more space above Music, Movies & TV and Books, so the kinds of media stand apart.

## 0.7.99

- Bug 45: "OSError: [Errno 22] Invalid argument" with Photos sorted by date taken (the Library does that over all of
  Pictures). Windows can't turn a date before 1970 into a timestamp, so one photo with an old or odd date taken
  stopped the sort. Dates are now compared directly; a file's Modified time Windows can't read is left out.

## 0.7.98

- Photos: a "Library" in the Folders list shows every photo and video in your Pictures folder and all its folders,
  grouped by year (a slightly bigger heading), then month (the same size as the week headings). Click a year or a
  month to fold it. Newest first to start with; it keeps its own sort, grouping and folds. Choose its folder with
  ⚙ › Library folder… (or right-click Library). Files only in OneDrive aren't downloaded: they show with the date
  from their name and no thumbnail. Library can be dragged anywhere in its section, like any folder.
- Folders list: dividers. Right-click a folder › "Add a divider below" puts a thin line under it; drag it up or down
  within its section; right-click it › "Remove divider".

## 0.7.97

- Print sheet: "Colour for printing" replaces the ☀ box and the % arrows. Click a photo (on the sheet or in the
  list) to set its Brightness, Warmth, Tint and Contrast; it changes on the sheet as you drag. Each photo shows what
  it gets ("☀ 21 · warmer"), Reset puts it back as it is, and "Same for every photo on this sheet" copies it to the
  rest. Only the print changes, never the photo. Every photo still starts brighter, at the amount you used last.
- Layouts tab: an "Album page" box under the heading sets the album's page size: Project Life's (was fixed at
  6 × 8) or, for a December Daily day, that view's. Set it once a year; 9 × 12 added to the sizes.

## 0.7.96

- December Daily: marking a day done in the date strip folds that day's group away (marking it not done opens it again).
- Layouts tab: the fold-down lists no longer open and close by themselves to match the page size.
- People: the top-bar button turns yellow while faces wait for you. The window's last button is a blue
  "Save choices", and it shows 50 suggestions at a time.
- Print sheet: the pin buttons are just 📌, a little more room above "Waiting", and no explanations at the bottom.
- Edit's "Picture" and the card window's "Add picture" are now "Insert"; every "Open in External Editor" button is
  "Open" with the top bar's Open icon.
- Photos' top bar: View, Edit, Convert, Open | Combine, QR code, Print | People | Steam | the rest.
- Bug 44: in the card window, "Layers on this card" with long names scrolled sideways and cut off its rows and
  "Bring back" (most visible once every text was taken off). Long names are now cut with "…".

## 0.7.95

- Edit: Print size (and Crop) closing by itself couldn't be made to happen here, so every time one closes, what
  closed it (a key, a button, the photo reloading…) is noted in edit.log in the app's cache folder
  (%LOCALAPPDATA%\MediaManager). Nothing changes on screen.

## 0.7.94

- Edit's Text tool: clicking a text once picks its box (not typing yet): the arrow keys nudge it 1 pixel, Shift+arrow
  10. Click inside the box, double-click it or type a letter to edit the words. Esc puts it back as it is. A new box
  you draw is typed in straight away, as before.

## 0.7.93

- Layouts tab (approved mock-up): drag a print from one pocket of the week's spread to another the same shape (either
  page), or from the strip of this week's print copies into a pocket. The pocket lights up blue if it fits, red if
  it's the wrong shape (letting go there does nothing); a print already there swaps places. The order is kept for
  the week in Layout plan.json; a small blue **Reset** puts them back in date order. Choosing another page for the
  week starts the order again. (December Daily's days still go by the size in each print's name.)
- Layouts tab: the "N photos selected" box is gone (the user's request; Fill's button says how many).

## 0.7.92

- Print sheet (approved mock-up): the grey "Left over" list is now **Waiting**: each photo still in the basket
  with a small picture of it. **📌 Must print** beside each: click it, or drag the photo onto the sheet, and the
  sheet is arranged again with every must-print photo on it and the rest fitted round them (every cut still all
  the way across). Photos on the sheet have a 📌 too (click to let one wait again). If the must-print photos
  don't all fit on one sheet, a note says which are left out.

## 0.7.91

- Print sheet: every photo opens with ☀ Brighter ticked (your printer prints dark), at the amount it had last time,
  else the last amount you used. Unticking is for that sheet only.
- **Bug 43:** the printer's Preferences (chosen in the print dialog) were still forgotten. Cause: not proven (Windows
  printers can't be tried here); Media Manager gave them back through Qt's own copy only. Fix: they're also made
  your own Windows default for that printer (Printing preferences, no admin needed), so every print starts from
  them, and what happens is noted in printer.log in the app's cache folder.

## 0.7.90

- Edit's Text tool has a blue Done button (and Enter), like Fill and Picture: it puts the text on the card and
  closes Text, so Save and close shows again. Add text is now a plain button.

## 0.7.89

- Fill view: a template's texts are in "Layers on this card" too: ✕ takes the text off whole (its words, its box on
  the card and its box in "Text on this card"); ↺ Bring back or Ctrl+Z puts it back.
- Fill view's Print size row says "Date:" (as Edit's).
- **Bug 41:** "Photos to choose from" drew photos on top of each other (thumbnails of other shapes arriving later).
  Every photo has the same slot now.
- **Bug 42:** a card saved from Fill showed "No date taken" in the grid: its tags weren't read after saving (the
  file had its date). They're read now.

## 0.7.88

- Fill view: "Layers on this card" (under the text list) lists a PSD template's picture layers, top first, each with
  a small picture (a group's layers are one row). ✕ takes one off this card only (the template file is never
  changed); "↺ Bring back" or Ctrl+Z puts it back; hovering a row outlines that layer on the card. Then ＋ Add
  picture… puts your own sticker there. Saved cards leave the removed layers out too.

## 0.7.87

- No program is named in the app any more: the Fill view's and Photo Templates' button says "Open in External
  Editor", and Print sheet's colour profile "None (as your External Editor prints)".

## 0.7.86

- Photos: a blue open-album mark (bottom right, after the basket) on a photo that has a print copy in the Project
  Life folder (Print size's "<photo> - <size> Border/No.jpg", a copy of a copy too). Seen by itself when a copy is
  saved, renamed or deleted.

## 0.7.85

- **Bug 40:** a print copy made from another print copy ("… - 3x4 Border - 4x4 Border.jpg") went into a pocket of
  its old size (3x4) instead of its new one (4x4). The last "<size> Border/No" in the name counts now.

## 0.7.84

- Edit: the top row is Crop, Flip ↔, Flip ↕ (two buttons now, their icons show the direction), Rotate, Blur |
  Print size | Text, Picture, Fill. The bottom row is Before | Reset, Cancel | Save and continue, Save and close,
  every button with an icon; Save and close is blue and Enter presses it.
- Every tool keeps its settings in the row under the top buttons; what saves, undoes or cancels sits bottom right
  in place of the main buttons while the tool is open, with the how-to bottom left. Crop: Cancel | Save crop.
  Text: Undo | Cancel | Add text (its settings on one row). Fill and Picture: Undo | Cancel | Done. Blur: Before |
  Undo | Cancel | Done. Print size: sizes | White border | Date, then Cancel | Save print copy.
- Undo on every tool that adds things one at a time (Text and Picture have the button now too).
- Layouts and Photo Templates are one tab, "Layouts" (behind Details, tabs still at the bottom): the week or day
  with small folder/print copies/look-again buttons; the spread with both pages drawn (prints in their pockets,
  empty pockets dashed orange with their size), described the same way; Planned/Missing, the waiting prints and
  the week's cards; the selected photos in one box; then one list of fold-downs: Pages, then each template size.
  The album page's size is open, the others folded but marked "N empty pockets" when the spread has one; Pages
  folds itself once the right page is chosen; clicking an empty pocket opens its size. Fill and "Only what fits"
  stay at the bottom.

## 0.7.83

**Bug 38:** the left-hand panel suddenly became very wide and couldn't be made narrower.
- Status: fixed.
- Cause: in a December Daily day, Photo Templates lists the pockets with the names of the photos in them. A very
  long name with no spaces (like "MV5BMTE2MzRhYTkt…_V1_FMjpg_UX1000_ - 4x4 Border") can't wrap, so the panel could
  not be narrower than that name, and Details, Layouts and Photo Templates share one width.
- Fix: long names there (and in the week's cards) are shortened with "…" in the middle; hover the pockets for the
  full names. Layouts and Photo Templates also sit in a scroll area now, so nothing in them can lock the width again.
- Test: tests/shell/test_panel_width.py.

**Bug 39:** the printer's Preferences (paper, colour correction off…) had to be chosen again and again.
- Status: fixed.
- Cause: Windows keeps what's chosen in the print dialog's Preferences in memory only. Media Manager kept it while
  it was open, but every restart (an update, Windows starting) went back to Windows' defaults.
- Fix: when you click Print, the printer and its Preferences are saved; at the first print after a start they're
  put back (checked by the printer's own driver first). Cancel saves nothing.
- Test: tests/shell/test_printer_setup.py (the Windows part can only be tried on your PC).

Print sheet's ☀ Brighter is remembered (your request): each photo keeps its ☀ and amount, and a photo you haven't
set yet starts the way you set the last box (on with its amount, or off).

## 0.7.82

- **Photos: Combine** (top bar, or right-click): select 2 to 4 photos in the order you want them and put them
  together into one new photo — Side by side, Stacked, or a Grid (3–4 photos) — with a gap (0–200 px) in white,
  black or a colour you pick. Whole photos, nothing cut off or made bigger. Saved beside the first photo as
  "<name> - combined.jpg" with its date taken; the originals stay. It then opens in Edit.

## 0.7.81

- **Show or hide columns** in Books and Movies & TV: right-click the column titles, or ⚙ › Columns. Name always
  shows; your choice is remembered. Music (which already had the right-click) gets ⚙ › Columns too.

## 0.7.80

- **Books: change Title, Author, Series and Year** by double-clicking them in the table. Saved into the book itself,
  so reading apps show them too (EPUB: its title, author, series and date; PDF: its Title and Author, and its series
  and year as Books' own fields). Series takes "Mistborn 2", "Mistborn #2" or "Mistborn, Book 2"; several authors
  with "&". New name follows at once. Double-clicking Name or New name still opens the book.

## 0.7.79

- **Books** (new section, under Movies & TV): add a Books folder and its EPUBs and PDFs are listed with their title,
  author, series and year, read from inside the book, else from the file name. The selected book's cover shows on
  the right. **Rename by pattern** gives them names from your own pattern (⚙ › Book names…: e.g.
  "{author} - {series} {number} - {title}"; empty fields are left out with their dash), after a list of the changes.
  Also Rename (F2), Move to (Ctrl+M), Delete, Open, Search, and "● N new" in the Folders list when books arrive.

## 0.7.78

- **Photos: ↑↓ next to Sort** reverses it: Date taken newest first, Name Z → A, Modified newest first, Size biggest
  first. Groups reverse too (the newest week on top); photos with no date taken stay at the end. Remembered; each
  label view keeps its own.

## 0.7.77

- **Blur background: Edges** (crisp ← → soft): how gently the subject fades into the blur. Starts at 25, softer
  than before. Saved with the edit, Print size copies too. Also on the phone (android-0.1.49).

## 0.7.76

- **Blur background** in Edit (Blur button or B): the subject is found by itself and everything else is blurred.
  Paint with the brush to fix it: Keep sharp or Blur, [ ] brush size, Ctrl+Z undoes a stroke, Strength slider,
  "Show what's sharp" tints what will be blurred, Find subject again. Saved like other edits; Print size copies too.
- **Save, keep editing** in Edit (Ctrl+S): saves and keeps the photo open, e.g. to use Print size next.
- **Bug 37:** the Layouts tab could keep showing the week selected just before.
  - Status: fixed.
  - Cause: a refresh asked for while the last one was still reading was dropped.
  - Fix: it is done once the reading finishes.
  - Test: tests/shell/test_print_and_layouts.py::test_in_the_project_life_folder_the_selected_group_counts.

## 0.7.75

- **Bug 36:** collapsed groups in a label view (December Daily…) came back open.
  - Status: fixed.
  - Cause: every label view saved its collapsed groups under the same folder (the one all views open underneath),
    and a view set its own grouping without bringing its list back, so the list for the folder's grouping was used.
  - Fix: each view keeps its own list, brought back when it sets its grouping. Groups never collapsed start open.
  - Test: tests/shell/test_photo_views.py::test_each_label_view_keeps_its_own_collapsed_groups.

## 0.7.74

- Print size (Edit and the card Fill page): the Week list ends with "Choose a date…", a calendar (today chosen,
  weeks starting as the album's do). The day picked is the print copy's date taken, so it lands in that day's week.

## 0.7.73

- December Daily: right-click a day's number in the strip to mark it done (for days finished with physical cards the
  app can't see). It turns green like a full day and its heading says "marked done"; hovering still shows the pockets
  the app counted. Right-click again to undo. The marks are kept with the December Daily view.

## 0.7.72

- December Daily: the strip above the grid shows only the day boxes (the "N of 31 days done" line is gone), so the
  photos start higher up.

## 0.7.71

- Label views (December Daily…) show a new Print size copy or saved card of a labelled photo straight away, no
  refresh needed. While a label view is open it also looks for new labelled photos in Camera Roll and Project Life
  every minute (was every 30 minutes).

## 0.7.70

- Print sheet basket: select photos in any folder or label view and press * to put them in the basket (* again
  takes them out). Each shows a basket mark with ✨ / 🖨 / !, and Print shows how many wait ("Print (5)").
  Print sheet opens with the basket's photos plus whatever is selected. Only the photos that go on a sheet you
  print or save leave the basket; the ones left over stay for the next sheet. The basket keeps a photo that's moved
  or renamed, and is kept between runs.

## 0.7.69

- The Project Life folder (and its folders) no longer shows photos with a label: they're for their label's album
  and show in its label view. The count says "Filter on: n of m shown" while some are hidden.

## 0.7.68

- Label views look for their photos in Camera Roll and Project Life only (all of Pictures took too long).
- A photo with a label is for that label's album (December Daily, a mini album…), not regular Project Life: the
  Layouts tab's week (Planned/Missing, fits, the week's prints) and the week's cards leave labelled photos out. In a
  label view, the Layouts tab uses that view's own photos.

## 0.7.67

- December Daily: photos with no print size in their names (the originals, "12-01-2026 07-17-50 PM.jpg") now count
  as Planned: each goes into a pocket of its shape (a tall photo into a 3x4, a wide one into a 6x4).
- December Daily: the day's strip ("December 1's prints and cards") no longer shows the Project Life week's prints
  when the week was still being read as the view opened.
- Folders list: more room above each section (Music, Movies & TV), the approved mock-up A.

## 0.7.66

- **Bug 35:** clicking a photo (often the first of a group) sometimes did nothing until you did something else.
  A plain click now always selects the photo under the pointer.

## 0.7.65

- Label views in the Folders list (Mini album…) now show that label's photos from every folder: all of OneDrive's
  Pictures (Camera Roll, "01 January 2026"…), the Project Life print folder and each view's own folder. They're
  looked for in the background (when a view is opened and every 30 minutes); the first time, photos Photos hasn't
  opened yet are read once (their label only). Photos only in OneDrive (not on this PC) aren't downloaded. The
  view's count in the Folders list is from every folder too. Group by Subfolder shows which folder each is from.

## 0.7.64

- Print sheet: the Printer profile box shows each profile's own name ("Canon iP8700 series MP…") instead of Canon's
  code file names (CNBC4DB0…); the file name shows on hover. The matte paper profile is found by that name too.

## 0.7.63

- Print sheet: select saved sheets ("Week 46 - Sheet 1.jpg") and click 🖨 Print sheet (Shift+S) to print them again
  as they are: each its own page, at real size, with the printer profile and the printer's Preferences as chosen.

## 0.7.62

- Print sheet: the printer and the Preferences chosen in the print dialog (paper, colour correction) are kept for the
  next print while the app is open. Each print used to start again from Windows' defaults.
- Text on cards (Edit's Text and the Fill window): select words and press B or I (or Ctrl+B / Ctrl+I while typing)
  to make just those words bold or italic. With nothing selected, B and I still change the whole text.
- Edit's Text: Ctrl+C with no words selected copies the whole text box (text, font, size, colour, place); Ctrl+V
  pastes it, on the same card (a little lower) or another one.
- Edit's Text: a press just outside the box being typed now takes hold of its frame to move it, instead of closing it
  and starting a new box; a click away from the box only closes it.

## 0.7.61

- Fill window and Edit's Text: while you move a text, green lines (like Edit's crop box) show when it's centred on
  the card left-to-right or top-to-bottom, and it snaps to the middle when it's close. It's the words that are
  centred, not their box. Pictures put on a card snap and show the lines the same way.

## 0.7.60

- Photo Templates: a PNG (or JPG) with the same name as a PSD is left out wherever it is in Digital Templates, not
  only beside the PSD (packs often keep them in separate "PNG" and "PSD" folders), so templates aren't listed twice.

## 0.7.59

- Fill window: a template's text box can be moved (drag the text) and made wider or narrower (drag its side
  handles; the text re-wraps). "Back to the template's text" puts it back where it was.
- Fill window: put other pictures on a card (a QR code, a small image) with ＋ Add picture…, or drag them onto the
  card from Explorer (or a photo from the strip onto the card outside the spots). They go on top of everything:
  drag to move, drag a corner to resize (proportions kept), Delete or right-click › Remove picture to take one off.
  "Pictures on this card" lists them, with ✕. The saved card has them; the template isn't changed.
- Edit: a Picture tool (I) for JPG/PNG cards does the same: Add picture…, or drop pictures from Explorer onto the
  card; drag to move, a corner to resize, Delete removes. Saved as the "- journaled" copy, like Text and Fill.

## 0.7.58

- Photo Templates: a template that comes as both a PSD and a PNG (or JPG) with the same name is listed once, as the
  PSD (the one that can be filled).

## 0.7.57

- Print sheet: every cut's crop-mark line now runs out to the very edge of the paper on all four sides, so the
  cutter can be lined up on it (the printer leaves off only the sliver it can't print). The crosses where cuts meet
  are still there.
- Music: Trim is a button in the top bar (after Volume) instead of in the right-click menu; Ctrl+T still works.
- Music › Tags › Extra: the Obsidian tag chips are a little smaller.

## 0.7.56

- Filling a Photo Template now uses the template's own layers (PSDs): each photo is cut to its spot's real shape
  (tilted or round spots too), and anything the template has above the photos — a title banner, labels, flowers —
  stays on top of them, like a clipping mask in Photoshop.
- The template's own text can be changed in the Fill window: "Text on this card" on the right lists each text; type
  to change it, and set its font, size, alignment, bold/italic and colour. Until you change it, it looks exactly as
  the template has it. "Back to the template's text" undoes it. Fonts the PC doesn't have are named.
- Print size in the Fill window, the same as Edit's: the size buttons, White border and the Week. The size in the
  template's name is chosen to start with; when the shapes differ, drag the card to move the frame. Save card makes
  the print copy (e.g. "3x4 - Day of Thanks - 12-06-2026.jpg", 1782 × 2340 px) in Project Life.
- Templates open in Windows' program for them, and the button says which ("Open in PhotoCraft"); ▾ › Open with…
  picks another. The same in the Photo Templates tab's right-click menu.
- The first time a template is filled its layers are read (a few seconds; a big one with shadows up to a minute),
  then kept; meanwhile it's shown as before.

## 0.7.55

- Photo Templates count photos, not shapes: any photo fits any spot (it's cropped to the spot, like a clipping mask,
  and you can move and zoom it in the Fill view). "✓ fits your 2 photos" / "needs 1 more photo" / "✓ fits (1 left
  over)"; "Only templates that fit" hides only templates with more spots than photos you picked.

## 0.7.54

- Photo Templates: fill a template's photo spots with your photos. Select photos in the grid; the tab says what you
  picked ("2 photos selected: 1 tall, 1 wide") and checks each template's spots against them ("✓ fits your 2
  photos" / "needs 1 more tall"; "Only templates that fit"). Double-click a template (or Fill with the selected
  photos…) to fill it; right-click › Open in Affinity.
- The Fill view (where Edit opens): the template big, its spots numbered, your photos in them. Drag inside a spot to
  move the photo, scroll to zoom it; drag a photo from the strip below onto a spot, or one spot onto another to swap
  them (or ⇄ Swap photos). Save card makes "<template> - MM-DD-YYYY.jpg" in Project Life at 600 DPI with photo 1's
  date and label, so it counts in December Daily's pockets and the Print sheet. The template is never changed.
- Under the templates: the week's cards. (A photo covers its spot's rectangle: a round spot or a frame over it gets
  covered.)
## 0.7.53

- December Daily is planned by day: each day is a spread of two facing pages. In the Layouts tab (with a December
  Daily day showing) you choose the day's right page; its left page is the back of the day before's right page 🔒.
  The four 6 × 4 page protectors are built in: 2 × 3x4, 1 × 6x4, 6 × 2x2, and 4x4 + 2 × 2x2.
- A day's prints and cards fill its pockets by the size in their names (3x4, 2x2…), so you never say which pocket a
  card went in. Planned / Missing by size, and the day's prints, under the spread.
- The day strip counts pockets: green = all filled, half green = started (hover: "3 of 5 pockets"), orange = nothing
  yet; "4 of 31 days done · 1 started · 26 to go". The day headers say "3 of 5 pockets". Click a day to show it in
  the Layouts and Photo Templates tabs (selecting a photo does too).
- Photo Templates (in December Daily): the day's pockets, and "Only sizes with an empty pocket".
- The label view's dialog has "Album page" (for December Daily; 6 × 4 this year).
## 0.7.52

- Print size: 2x2 and 4x4 (square), with or without the white border like the other sizes, for December Daily's
  pockets. 4x4 = 2340 × 2340 px and 2x2 = 1170 × 1170 px at 600 DPI (4 in = 2340 px, as in your other sizes).
## 0.7.51

- December Daily: a label view named "December Daily" is grouped by day with every day of December shown; the days
  with nothing yet are in orange ("nothing yet"). Above the photos: "December Daily · 3 of 31 days done · 28 to go"
  and a box for each day (green = has a card, orange = still to do); click a day to jump to it.
## 0.7.50

- Edit › T Text (T): drag a box on a card (or click) and type your journaling. Font (any installed font, emoji
  too), size, bold, italic, colour, alignment and line spacing; the font and colour stay until you change them.
  Click text you added to change it; Add text = Ctrl+Enter.
- Edit › Fill (F): Recolour (the colour you click becomes exactly the colour you picked, its texture kept) or Flat
  fill; Tolerance (how close a colour must be to be filled) and All matching; Ctrl+Z undoes the last fill.
- Colours: the swatch, an eyedropper, your recent colours, and Photo…: a photo beside the card with its main
  colours, to match a card to its photos (it stays while you go from card to card).
- Saving a card with text or fills makes a copy, "<name> - journaled.jpg/png"; the blank card stays. JPG and PNG.
## 0.7.49

- Print sheet: a photo with a label has its label printed beside it instead of its week (the name of your label view
  for it, e.g. "December Daily", else the label itself); photos without one still show their week.
- Save sheet: the file is named after what's printed on the sheet, in week order, e.g.
  "Week 47, December Daily, Week 50 - Sheet 1.jpg".

## 0.7.48

- Print sheet: a full crop-mark cross at every corner, the outside ones too (they only pointed outwards there), so
  every piece keeps marks along its edges whichever cut you make first.
- Folders list: label views (Mini album…) show a count too: the photos in their folder with that label, as far as
  Photos knows them (a photo it has never read is counted once its folder has been opened).

## 0.7.47

- Folders list (your approved mock-up): a small grey number after each folder's name says how many items are in it
  (photos and videos, songs, or videos; counted again every minute and when the list changes).
- Print sheet (your approved mock-up): the crop marks are longer (0.5 in), and where cuts meet between photos there's
  a cross along the cuts in every direction (on the line between two prints' white borders, never on a picture).

## 0.7.46

- Move to: the folder you moved to last is at the top: first in Photos' list (then favorites, then the other recent
  folders), first in Music's Move to menu, and Movies & TV's folder picker opens in it.
- Shift+P opens AND closes the big preview wherever you clicked last (it didn't close when the focus was in Details).
- Details › Date taken: the "Also set Windows dates" checkbox is gone; the Windows Created and Modified dates are
  always set too.
- Details no longer gets cut off on the right: the saved place buttons in Location wrap onto more lines.
- Print sheet: the preview's photos are sharp (drawn from bigger copies).
- Print sheet › Save sheet: the file is named after every week on the sheet ("Week 33, Week 34, Week 35 - Sheet 1.jpg").

## 0.7.45

- Starts with Windows: when you sign in, Media Manager starts in the tray (click its icon to open it). Switch it off
  with "Start with Windows" in the tray icon's menu (or in Windows' Settings › Apps › Startup).

## 0.7.44

- Layouts panel (your approved mock-up): no "print copies" line or "Week N's spread" heading; the left page says
  "from Week N"; one line "Planned: … ·· Missing: …" (Planned in green, Missing in orange); and small thumbnails of
  the week's print copies waiting in Project Life (hover for the name, double-click to select it in the grid).

## 0.7.43

- Photos: switching folders no longer puts every photo in "No date taken" while they're read again. What was read
  from each photo (Date Taken, keywords, labels…) is remembered, also after closing the app, so a folder opens already
  sorted and grouped. It's still read again in the background, and a photo that changed since is never taken from
  memory.

## 0.7.42

- Fixed: after changing folders, a photo from a collapsed group could show up in the top-left corner of
  Photos, over the group headings (when its thumbnail finished loading).

## 0.7.41

- Label folders in the Folders list have a bar down their left side in the label's colour.

## 0.7.40

- Updates itself: a little after it starts (and once a day) it checks for a newer version; if there is one, a note
  pops up by the clock. Click it (or "Update to …" in the tray icon's menu) and it downloads the new version, closes,
  and starts again. "Check for updates" in the tray menu checks right away. This is the last version to install by hand.

## 0.7.39

- People: "✕ No to all shown", beside "✓ Yes to all shown".

## 0.7.38

- People: a face you said No to gets a red outline, as a Yes gets a green one.

## 0.7.37

- Photos: label views. Save a label as its own Folders-list entry (the folder button's menu › "Save a label as a
  Folders-list entry…"), e.g. "Mini album" = the Red photos in Project Life. It shows only those photos, with its
  own grouping, sort and Filter; the folder's own view is left as it was. Right-click the entry to rename, change
  the label or remove it.
- Movies & TV folders in the Folders list no longer have a 🎞/📺 icon (like every other entry; hover says which).

## 0.7.36

- Photos: the View drop-down moved into the ⚙ Settings menu (at the top, as "View ▸").

## 0.7.35

- Details › Labels: the "None" button (removes all labels) shows a line eraser instead of the tiny ⊘.

## 0.7.34

- Top bars: smaller icons (16 px), closer together.

## 0.7.33

- Details: no more empty gaps under Preview, under Date taken's Set row, or in Rename. Those lines only take room
  while they say something.

## 0.7.32

- Details: the section headings (Labels, Keywords, Date taken, Location, Rename) are a little smaller.
- Details › Location: no empty gap under From GPS / Clear (its note line only shows while it says something).

## 0.7.31

- Photos: a QR code button in the top bar (after Print), so a video's QR print needs no right-click. It's on when
  one video is selected.

## 0.7.30

- Line icons (the phone app's drawings) on every top bar, in Edit and in the right-click menus (your approved
  mock-up, Option B). A section's own actions are an icon and a short word (View, Convert, Edit, Print, Steam, People,
  Open; Keep, Convert, Volume; Play, Rename for Plex); Rename, Move to, Delete, Show in Explorer and Refresh are
  icons only. Menus stay words with ▾. Hover any icon for its name and shortcut. The icons follow the theme.
- The folder button is a folder icon with ▾: hover shows the whole folder path, and so does the top of its menu.
- Right-click menus: the same icons as the bars instead of emoji, shortcuts on the right.

## 0.7.29

- New files show up by themselves in Photos, Music and Movies & TV, no F5: the open folder is watched, and looked at
  every 30 seconds too (e.g. for a new subfolder). Only a real change reloads a list, keeping the selection and
  scroll; Music never reloads while tags are being edited or a job is running.
- Fixed: after F5 or coming back to Photos, every photo was in "No date taken" and the thumbnails bunched up in the
  top-left for a few seconds. What's known about an unchanged file (dates, keywords, thumbnail) is now kept.
- No "missing data" ! in the print folder (Project Life): those are Print size copies, not the real photos.

## 0.7.28

- Edit › Detail: Noise reduction (None ↔ Smoother) smooths the grain and colour speckles that brightening
  brings out, keeping edges. It's done before Clarity and Sharpness, so they don't make the grain stronger.
  "Same as last edit" includes it. (PC only; the phone's edits don't have it.)

## 0.7.27

- Edit › Print size: the crop box starts as big as the chosen shape allows (touching two sides of the photo,
  centred), and again when you pick another size, so you only ever make it smaller.

## 0.7.26

- Photos: right-click a video › "QR code for print…": a 2 × 2 in square at 600 DPI with Print size's white border,
  saved into the print folder ("Clip - QR 2x2.jpg") dated to the video's week. The code is the video's OneDrive
  link that anyone can open to watch it (no account needed); it stays the same, and follows the video when it's
  renamed or moved within OneDrive. The first time, sign in to OneDrive on this PC with a code (as on the phone).

## 0.7.25

- Fixed: a keyword set made on the phone (Nevada) could be lost on the PC, and then on the phone too. The PC
  kept "the phone's changes are done up to here" in a different settings file from the keyword sets, so when an
  older copy of the keyword sets was saved over the new ones, the PC still thought the change was done. It's now
  kept with the keyword sets, so they can only go back together, and the phone's change is simply done again.
  The phone's changes still waiting in OneDrive (Nevada among them) are done again once, at the first start.

## 0.7.24

- Photos › 👤 People: faces in your Pictures folder are looked for in the background (on this PC only; photos that
  are only in OneDrive, not on this PC, are skipped so nothing is downloaded). Each person is a keyword you use
  (mom, me, josh, teela, aunt c, kandy, kahner, leikkona, pharos, kirothia, brooklyn, rowan; "＋ Learn someone
  else…" adds more); their face is learned from photos with their keyword and one face. The People window shows,
  per person, the photos that look like them but don't have their keyword, best first, with the face outlined:
  ✓ Yes / ✕ No, then Tag writes the keyword to the yes ones. Nothing is tagged without your yes; no's are
  remembered. The number on the button is how many are waiting. (OpenCV's YuNet and SFace models.)

## 0.7.23

- Movies & TV › Rename for Plex writes titles in Title Case, Chicago style (as the titles Plex shows):
  "gone.with.the.wind.1939" -> "Gone with the Wind (1939)"; articles, and/but/or and prepositions stay small
  unless first or last. Roman numerals and abbreviations (II, IV, US, SVU, NCIS, FBI…) in capitals; words the
  name already has in capitals (SVU, WALL·E) or with a capital inside (McDonald) are kept. Its preview shows the
  new names before anything is renamed.

## 0.7.22

- Saved places (Details › Location) sync with the phone (Android 0.1.45), like keyword sets: a place added or
  removed on either one reaches the other through OneDrive (the PC within a minute while it runs; the phone at its
  next sync). If both change their list before they meet, the later change wins.

## 0.7.21

- Details › Location: saved places above the boxes. One click fills City, State and Country for the selected
  photos (for photos without GPS); "fernley" (fernley, nevada, usa) is there already. ＋ saves the place in the
  boxes as a new button; right-click a place to remove it. (The phone has the same, beside Location.)

## 0.7.20

- Details › Keywords: typing a keyword suggests ones you already have (every keyword set's, and those on the
  photos in the folder), as the Location boxes suggest places; several typed with commas, the last one is
  completed. The Android app (0.1.40) suggests them too, under "+ Add".

## 0.7.19

- Photos: an orange ! in a photo's corner (beside ✨ and 🖨) when it's missing data: its name isn't in your
  rename format, it has no keywords, or no location (City / State / Country). Hover over the photo to see what's
  missing. It replaces the orange "⚠ name". View › "Mark photos missing data" turns it on or off; Filter ›
  "! Missing data" shows only those. The Android app (0.1.38) marks them the same way.

## 0.7.18

- Your settings, a copy in OneDrive (Documents › Phone › Media Manager › PC settings): Photos', Music's and Media
  Manager's settings and the Steam/video import lists, copied when Media Manager closes. On a PC that has none
  of them yet (a new PC, Windows set up again) they're put back at start. (A newly downloaded version on the same
  PC already keeps its settings: they live in %APPDATA%, not next to the program.)

## 0.7.17

- Location › From GPS writes the places in lower case ("queens", "new york", "usa"), as you've always typed them;
  on the phone too (0.1.36). Typed places are kept exactly as typed.

## 0.7.16

- Location › From GPS writes "USA" for the United States (as you've always typed it), on the phone too (0.1.35).

## 0.7.15

- Photos › Details: a Location section (City, State, Country), after Date taken. Type into a box and press Enter
  to set it for every selected photo (places used in the folder are suggested; "Different" when they differ).
  From GPS looks up where each photo was taken (OpenStreetMap; only the position is sent, only when pressed);
  Clear empties them. Saved in XMP-photoshop and, for JPEG/TIFF, IPTC (City, Province-State, Country).
  The Android app (0.1.34) edits the same fields.

## 0.7.14

- Keyword sets from the phone: sets made, changed, renamed or deleted in the Android app (0.1.33) come to Photos'
  Keywords panel within a minute while Media Manager runs (or at its next start). The phone gets the PC's sets
  within a minute too (companion.json is written every minute when something changed, not only at start/close).

## 0.7.13

- Edit: Highlights only changes the bright tones now, as Shadows does since 0.7.12 (before, ±100 moved mid-grey
  by 44 of 255 levels). Brighter never blows the brights out to white. Auto's Highlights uses the new curve.
  (The Android app edits the same way.)

## 0.7.12

- Edit: Shadows only changes the dark tones now. Before, +100 also lifted mid-grey by 44 of 255 levels (and even
  light tones a little), so it brightened the whole photo. Shadows darker no longer crushes dark tones to black.
  Auto's Shadows suggestion uses the new curve. (The Android app edits the same way.)
- Edit: Brightness is under Contrast (on the phone too).

## 0.7.11

- Music: ✂ Trim… (right-click a song, or Ctrl+T): drag the handles on the song's waveform (or type the times) to
  cut off its start and/or end, with a fade in and fade out; listen first ("Play from here", "Play the last 5 s").
  MP3s aren't re-encoded: the cut is made between MP3 frames (about 1/40 s) and fades turn down each frame's own
  volume (1.5 dB steps). FLAC is trimmed with ffmpeg (lossless). The original goes to the Recycle Bin; tags,
  lyrics and the .txt are kept, and ReplayGain is measured again.

## 0.7.10

- Steam screenshots from the phone: the Android app's Settings › Steam screenshots › Import now leaves a request in
  OneDrive; Media Manager (running, e.g. in the tray) sees it within a minute and runs the same Steam import as
  Photos' button, with its settings, then tells the phone how many it imported.

## 0.7.9

- Print sheet: Greys and Browns are gone from Colours to check: pick them (or any colour) with the eyedropper.
  (A grey/brown letter chosen before isn't used any more.)
- Each photo's week ("Week 46") is printed small in light grey beside it, in the white round the arrangement
  (above, below, or along its side, between the crop marks), never on a photo or its border.
- Fixed: the panel beside the sheet was cut off at the left (long file names pushed it wider; they're shortened
  in the middle now, the full name on hover), and refreshing it could leave old rows drawn over the new ones.

## 0.7.8

- Print sheet: "Colours to check" beside the sheet. Greys and browns as before, and ＋ Pick colour: click any
  colour your printer gets wrong in a photo on the sheet (up to four, e.g. a purple and a yellow). Each picked
  colour gets two letters from the 🎨 Colour check: Shade (e.g. A more blue … G more pink for a purple) and
  Strength (A duller … G brighter). Printing (and saving) then changes only colours like it (the same hue,
  similar strength, light or dark); ✕ removes one. Remembered for every sheet.
- The 🎨 Colour check page has a row for each: greys, browns, and each picked colour's shade and strength, a
  piece of the photo round where you picked it, in seven versions A–G.

## 0.7.7

- Photos: Filter → 🖨 Printed / Not printed (by the 🖨 mark from Print sheet), to see what's left to print.

## 0.7.6

- 🎨 Colour check uses the photos on the sheet: the greyest and the brownest parts of them (up to three of each),
  in columns A–G, greys above and browns below, on its own page. With no photos (or no grey/brown in them) it
  uses the plain swatches.

## 0.7.5

- Print sheet opens with no photos selected too (Ctrl+P), so you can print the 🎨 Colour check (its own page)
  and set the printer profile without choosing photos first.

## 0.7.4

- Print sheet: every cut now goes all the way across the sheet, so lined up on the crop marks at both ends it
  never touches a photo, whatever order you cut in. The photos form a grid (every photo in a column the same
  width, every photo in a row the same height); mixes that can't share such a grid wait for the next sheet.
- Crop marks at both ends of every cut: above and below each column line, left and right of each row line.

## 0.7.3

- Print sheet makes one sheet, filled as well as it can be; the photos that don't fit are listed as Left over,
  not printed and not marked 🖨, ready for the next sheet.
- Picking a photo on the sheet colours its name in the list (☀ Brighter), and clicking a name picks the photo.
- Ctrl+P opens Print sheet (Shift+S still works).

## 0.7.2

- Print sheet: Printer profile. Media Manager finds the Canon iP8700 series (your iP8720) Matte Photo Paper
  profile that came with the printer driver, and converts the sheet's colours for that printer and paper when
  printing (and the colour check). Turn the Canon driver's own colour correction off then: Main → Color/Intensity:
  Manual → Set… → Matching → Color Correction: None. "None" prints as before.

## 0.7.1

- Print sheet: 🎨 Colour check prints a page of grey and brown swatches in seven columns, A (cooler) … D (as it
  is) … G (warmer). Choose the column that looked right on your paper for Greys and for Browns (beside it); the
  sheets then print (and save) with that fix, on greys and browns only. The screen and your print copies stay
  as they are.

## 0.7.0

- Photos: 🖨 Print sheet (Shift+S, also right-click). The selected print copies laid out on 8.5 × 11 paper to
  waste as little as possible (as few sheets as it can, portrait or landscape, photos turned sideways when that
  fits more on; upright when it fits just as well), touching edge to edge, cuttable in straight passes, and
  centred on the paper at their real size (never resized; 1/8 in kept clear at the edges).
  - Light grey crop marks in the white round the photos (never on one).
  - ☀ Brighter per photo, each its own amount (21% to start, your Affinity brightness layer), on the sheet only.
  - Turn selected, Auto-arrange, and drag a photo onto another the same size to swap them.
  - Print… prints straight from Media Manager; Save sheets writes "Week 46 - Sheet 1.jpg" (600 DPI) in
    Project Life (the Layouts panel doesn't count saved sheets as print copies).
  - Printed print copies get a 🖨 in a dark circle, bottom-right (next to ✨).

## 0.6.15

- Fixed: closing 0.6.14 showed "AttributeError: 'NoneType' object has no attribute 'flush'" (and could leave it
  running). The installed app has no console window to flush.

## 0.6.14

- Fixed: after closing, Media Manager could stay running with its title bar frozen on the screen. It waited for
  the template tabs to finish reading Digital Templates (every PSD, start to end, in OneDrive: a download for
  online-only files). Now closing doesn't wait for anything that only reads, and the program always ends.
- The template tabs read only a PSD's layer list (a few KB), and its thumbnail once (kept with Photos'
  thumbnails), instead of the whole file every time something in the folder changed.

## 0.6.13

- Photos shows Photoshop files (.psd) with their picture, at any thumbnail size; double-click opens one in its
  program. (Like .af files, nothing is written to them.)
- Group by → Template size: the files' names' sizes, as the Photo Templates tab: Layouts (PL) first, then 3x4,
  6x4, 3x8, 4x4, 6x8, 6x12, any other size, and "No size in the name". Remembered for that folder only.

## 0.6.12

- Two tabs behind Details instead of five:
  - Layouts (as before 0.6.11): only your page-protector layouts, the "PL …" JPGs (and the three built in),
    with the week's spread, the plan and "fits".
  - Photo Templates: every other template in Digital Templates (the cards and pages that go inside a pocket),
    grouped by the size their names start with: 3x4, 6x4, 3x8, 4x4, 6x8, 6x12 (any other size gets its own
    group too), then Other. Click a heading to fold it; double-click a template to open it in Affinity.
  Both update by themselves when you add or rename a file.

## 0.6.11

- The Layouts tab is now "6x8": your hand-drawn PL pages and the 6x8 PSDs ("6x8 - …"). A PSD's photo spots are
  its layers named with "photo" (photo, clip photo, 1-PHOTO, PHOTO HERE…), counted tall/wide like pockets.
- New tabs behind Details for the other templates in Digital Templates, by the size their names start with:
  3x4 + 6x4, 3x8, 4x4, and Other (6x12, and anything without a size). Each shows the thumbnail, the name and
  how many photo spots it has; double-click opens it (in Affinity).
- All the tabs update by themselves when you add, rename or delete a template (a renamed one moves to its new
  tab). Subfolders of Digital Templates count too.

## 0.6.10

- Crop and Print size: the cut-off area is darker; the arrow keys nudge the box (Shift: 10× as far); green
  lines show when the box is in the middle left-right or top-bottom, and dragging or nudging it stops there.
- Print size: a button for each size (3x4, 6x4, 3x8, 6x8), then White border, then Week.
- Open (Ctrl+O, and now Shift+X) opens every selected file, not just one (an open Affinity gets them all).
- Folders panel: drag a folder up or down within its section to put them in your order. While you drag photos
  over a photo folder, that folder lights up.
- Layouts: the "Next…" and "Double-click…" lines are gone, and so is the ✗ before "needs…".

## 0.6.9

- Print size: the bar no longer shows the pixel size, DPI and inches (only Size, White border and Week).

## 0.6.8

- Weeks are your scrapbook's weeks everywhere (Group by Week taken, Print size, Layouts): each year's Week 1
  starts on January 1, and a short first week is part of Week 1 (2026: Jan 1–10, 2027: Jan 1–9); the last
  week ends on December 31. Today is Week 46.
- Print size: Week ▾. The print copy gets a date taken in that week, so cards without a date go in their week
  too. A photo starts with its own week, a card with the week you chose last. A photo printed for another week
  is moved into it by whole weeks (the original isn't touched).
- Layouts: the week's spread. Double-click a layout (or right-click → Use for the right page) to put it on
  this week's right page; the back of that sheet is next week's left page, shown 🔒 and mirrored. "Fits" is
  for the whole spread, and the panel says what next week's locked page will need, so you can crop ahead.
  Week 1 starts the album: both its pages are yours to choose. The plan is saved in Project Life as
  "Layout plan.json".

## 0.6.7

- Photos: Group by → Subfolder. The open folder's subfolders (Week 1, Week 2… in number order) each become a
  group, with the files that aren't in a subfolder under "In this folder".
- Each folder keeps its own grouping: change it in one folder and the others stay as they were. Folders you
  haven't set use the grouping you had before.
- Layouts: in the Project Life folder (or a folder in it), the panel counts the group you've selected in the grid
  (a subfolder, a week, "No date taken"…), whether the pictures have a date or not. Elsewhere it counts the
  print copies from the selected photo's week, as before.

## 0.6.6

- Photos shows Affinity documents (.af) with a thumbnail (the preview Affinity keeps inside the file); double-click
  or Enter opens one in Affinity (whatever Windows opens .af files with). Nothing is written to them.

## 0.6.5

- Fixed: Layouts showed as a panel of its own (next to Details, taking room) instead of behind Details. It's a
  tab of Details again, wherever your Details panel is (also if you move it): click Layouts at the bottom of
  the panel to bring it over Details, Details to go back.

## 0.6.4

- Edit: 🖨 Print size (P), for the scrapbook. Pick 3x4 (tall), 6x4 (wide), 3x8 or 6x8 and tick White border or
  not; the crop box takes the right shape. Save print copy makes "IMG_2041 - 3x4 Border.jpg" in the Project Life
  folder: cropped, resized to your Affinity sizes at 600 DPI (3x4 = 1782 × 2340 px, 6x4 = 3520 × 2340 px…),
  with an even white border (63 px, 0.105 in) inside that size, JPG at top quality, its date and keywords kept,
  your sliders and flip/rotate included. The original isn't touched; a name that's taken gets (2), (3)…
- Layouts: a tab next to Details (Photos). Your page layouts from Digital Templates (any picture of the boxes;
  the three you sent are built in), each with its tall and wide pockets, and whether the print copies from the
  selected photo's week fill it.
## 0.6.3

- Edit and the big preview keep your zoom when you go to the previous/next photo (←/→); it goes back to
  fitted when you close Edit or the big preview.

## 0.6.2

- Edit: ⇋ Flip ▾ (Flip horizontal H, Flip vertical V) and ↻ Rotate (R, 90° clockwise), right of Crop. Shown at
  once (Before too), saved with Save like the sliders (✨, original to the Recycle Bin), undone by Reset/Cancel.
  A crop drawn after turning follows the photo as you see it. "Same as last edit" keeps to the sliders.
- The Android app (0.1.8) has the same ⇋ Flip and ↻ buttons; a turn made on the phone is done to the OneDrive
  copy too.

## 0.6.1

- Movies & TV: when a video is dropped into one of your folders, the folder turns orange in the Folders list with
  "● N new" (hover for the names), and a note pops up by the clock (click it to open the folder). Opening the
  folder clears it. Folders are checked every minute; videos you move there with Move to… don't count as new.
- companion.json (for the Android app) moved to OneDrive › Documents › Phone › Media Manager; the old
  OneDrive › Media Manager folder is removed.

## 0.6.0

- For the Android companion app: Media Manager keeps OneDrive › Media Manager › companion.json up to date (your
  keyword sets, rename pattern, "date from file name" templates and last edit), so the phone uses the same ones.
- Photos edited on the phone show ✨ too (the phone marks them in XMP photoshop:History, as it can't write the
  EXIF tag the PC uses).

## 0.5.2

- Shift+P opens and closes the big preview again, for photos too (Shift+E is Edit).
- Double-clicking (or Enter on) a photo opens Edit; a video opens the big preview.

## 0.5.1

- Fixed: Sharpness hardly did anything (about 0.3/255 on a phone photo, invisible). It now sharpens about 4 px
  on a 4032 px photo, up to 4×; the preview matches the saved photo.
- Photos open in Edit instead of the big preview: double-click, Enter, Shift+P and right-click → Preview.
  The big preview is left for videos and for comparing several photos; it has no Close button (Esc closes).
- Crop is in the Edit view, as it was in the big preview: Crop (C) above the photo, then Aspect ratio · Save as
  a copy · Save crop (Enter) · Cancel. The sliders are kept; right-click → Crop… opens Edit and starts cropping.
- The Folders panel shows only with the photo list (not in Edit or the big preview).
- A "Move to…" button at the bottom of the Details panel, under Rename (same as right-click → Move to…).
- Delete while editing sends the photo to the Recycle Bin and goes on to the next one (Move to… does too).
- The Details panel's section headings are a little bigger.

## 0.5.0

- Edit now opens inside the main window, like the big preview: the photo (with Hold for Before · Reset ·
  Cancel · Save under it) in the photo area, the sliders in the Folders panel's place, and Photos' Details
  panel where you keep it, so you can label, add keywords, set dates and rename while editing. Leaving Edit
  brings the Folders panel back.
- ←/→ go to the previous/next photo while editing (asking "Save the edit?" first if you changed something).
- "Auto all" is gone. "Pick white" and a new "Same as last edit" (sets every slider the way you saved the
  previous photo) sit between the adjustments and the colour sliders.
- The mouse wheel also zooms out, below fit-to-screen (down to a quarter), in the Edit view and the big preview.

## 0.4.5

- Photos saved from the Edit window show ✨ in a dark circle in the bottom-right corner of their thumbnail
  (and in the big preview). The mark is kept in the photo itself (EXIF ProcessingSoftware "Media Manager
  edit"), so it stays when the photo is renamed, moved or copied. Photos edited before 0.4.5 don't have it.

## 0.4.4

- Edit window: a Brightness slider (darker ← → brighter mid-tones; black and white stay put), with its
  checkbox, ↺ and A (Auto all includes it).
- Mouse-wheel zoom, towards the pointer, in the Edit window and in Photos' big preview. While zoomed in, drag
  to look around (in the Edit window, drag near the line to move the line).
- Shift+E also closes the Edit window (it asks "Save the edit?" if you changed anything).

## 0.4.3

- Edit window: a DETAIL section with Sharpness (none → more) and Clarity (softer ← → more punch: contrast in
  the mid-tones over larger areas, for texture, clouds and fabric). Each has its checkbox, ↺ and A; Auto all
  sets a gentle, print-friendly amount of both. Their size follows the photo's, so the preview matches the
  saved full-size photo; dragging them stays quick.

## 0.4.2

- Edit window: a checkbox on the left of every slider. Untick it to see the photo as if that slider had never
  been moved (it's left out when saving too); its value is kept, so ticking it again brings it back.
- Saturation sliders: All colours, then Red, Orange, Yellow, Green, Aqua, Blue, Purple and Pink
  (less colour ← → more colour), each with its ↺ and checkbox.
- The sliders sit in one column you can scroll: LIGHT & COLOUR, then SATURATION.

## 0.4.1

- Edit window: opens maximized (it has Minimize / Maximize buttons now); the before/after line starts at the
  left, so you see the whole edit first.
- Each slider: click a spot to jump there; a ↺ arrow puts it back to 0; an "A" sets it from the photo.
  "Auto all" sets all five.
- White balance: "Pick white", then click something in the photo that should be white or grey; the two colour
  sliders move to make it neutral.
- The sliders are about twice as strong at their ends.

## 0.4.0

- Photos: Edit (button after Convert, Shift+E, or right-click → Edit…). Five sliders: Blue ↔ Yellow,
  Green ↔ Red, Contrast, Shadows, Highlights. The photo shows the original left of a line and the edit right
  of it (drag the line); hold "Hold for Before" or the space bar to see the whole original. Save replaces the
  photo, keeping its date taken, keywords, labels and other details; the original goes to the Recycle Bin.
  HEIC photos are saved as JPG.
- Minimize to the tray: the minimize button hides Media Manager to the tray; click the icon to bring it back.
  Right-click the icon for Show, a "Minimize to the tray" tick (to turn it off) and Quit.
- No pop-up after a Steam import (the status bar says how many were imported).

## 0.3.2

- Music: the check-up no longer shows "Kept this week".
- Photos: a Steam import button in the top bar, between Convert and Open (still also under ⚙).
- Fixed: a light line along the top of every top bar made it look out of step with the panel titles beside
  it. The bars keep their height and their bottom line.

## 0.3.1

- Fixed: the Obsidian tag chips were gone. 0.3.0 reset Music's tag cache, so it knew no tags until the Library
  was opened again. The cache is kept now, and when it has nothing from the Library, the Library is read in the
  background at start-up (chips, drop-downs and the check-up know its songs straight away).
- Obsidian notes is one line now, above Obsidian tags (the chips stay right under the tags).

## 0.3.0

- Scrubbing: every playback timeline (Music, Photos videos, Movies & TV) jumps to where you click and
  follows the mouse while you drag, playing from there (Music used to jump only when you let go).
- Music: new "Obsidian notes" box on the Tags panel's Extra tab. Saved in the file as TXXX:Obsidian Notes (MP3) /
  OBSIDIAN NOTES (FLAC), one value; also in the Keep review.
  For the Obsidian Media Manager plugin to add to a note's Notes property.

## 0.2.2

- Top-bar icons follow one rule in every section: the shared buttons are small icons (✏️ Rename, ➡️ Move to,
  🗑 Delete, 📁 Show in Explorer, ⟳ Refresh, ⚙ Settings; point at one to see its name), and each section's
  own buttons are words without icons (Keep, Convert, Play, Song list ▾, View ▾…).
- Music's "Convert to MP3" button now says "Convert". Right-click menus keep the full names.

## 0.2.1

- Fixed: Photos' keyword chips and label buttons were giant again (and the panel cut off). Moving the panel
  out of Photo Manager's window had lost Photo Manager's own button styles; the panel keeps them now.
- Fixed: panels jumped to a very wide size when switching between sections. Each panel's size is
  remembered and put back.
- Collapsed photo groups are remembered for each folder and grouping, also after closing the app.

## 0.2.0

- Top bars laid out the same way in every section: the section's own buttons, then Rename · Move to ·
  Delete · Show in Explorer, then Search; on the right the 📂 folder button, ⟳ Refresh and ⚙ ▾.
  - Photos: the Tools / View menu row is gone (its menus are under ⚙ ▾ and ▦ View ▾); new Rename button and a
    search box (by name); the folder button opens, types or adds folders, so "Browse folders…" is gone
    from the Folders list.
  - Music: new Move to (with the lyrics .txt); the folder button holds Add Folder and the saved search.
  - Movies & TV: the folder button holds Add a Movies / TV Shows folder.
- Tags panel: Rating sits on its own line under the word Rating, so the panel can be about 80 px narrower.
- Photos' side panel (Preview, Labels, Keywords, Date taken, Rename) can be dragged to any edge like the others.
  It looks the same; it never opens narrower than its contents.

## 0.1.1

- Fixed: clicks were ignored all over the window (songs couldn't be picked one after another, photo group
  headings did nothing and had no right-click menu). The Movies player used Qt's video widget, which puts a
  separate native window inside the app; on Windows that stopped clicks and redraws elsewhere. Movies now
  draw their frames themselves, as Photo Manager's preview does.
- The Folders, Selected (album art + check-up) and Tags panels can each be dragged by their title to any
  edge of the window; where you put them is remembered. Selected and Tags show while Music is open.
- Movies & TV: a long folder path in the toolbar no longer pushes the player off the window.

## 0.1.0

- First version: Photo Manager 0.13.0 and Music Manager 0.8.2 in one window, plus Movies & TV.
- One Folders list grouped by kind (Photos & Videos, Music, Movies & TV). Photo favorites, Photo Manager's
  folder tree (📂 Browse folders…), music views and saved searches, and Movies / TV Shows folders.
- Photos can still be dropped on a photo folder in the list to move them there (Ctrl to copy).
- Music's album art card and library check-up sit under the Folders list while Music is open.
- Movies & TV: list and play videos; Rename for Plex with a preview; Rename (F2); Move to; Delete; Show in Explorer.
  Subtitles and .nfo files follow their video.
- Only one thing plays at a time: switching kinds pauses what was playing.
