# Media Manager — notes for agents

Windows 11 desktop app, Python 3.12 + PySide6. Combines two existing apps plus a new part:

- `photo_manager/` — Photo Manager (theshayneb/photo-manager), copied as it is. Developed in its own repo;
  copy later versions in rather than changing it here. Its right-hand panel must NOT be changed (user's request; except the cards redesign the user approved, 0.7.107).
- `music_manager/` — Music Manager (theshayneb/music-manger), copied as it is; same rule.
- `media_manager/` — the shell: `app.py` (start-up, `--self-test`), `shell.py` (`MediaWindow`: one grouped
  Folders list + a QStackedWidget with the three parts), `settings.py` (`%APPDATA%\MediaManager`),
  `books/` (Books, below), `movies/` (Movies & TV: `naming.py` (+ `title_case`: Chicago style, the user's choice), `files.py`, `window.py`, `watch.py` = the "● N new" alert).
- `bars.py` lays out every section's top bar the same way (user's "Option A"): it re-orders Photo/Music's
  own toolbar actions and widgets (shortcuts kept) and adds the 📂 folder button, ⚙ ▾, Photos' search and
  Music's Move to. Photos' menu row is hidden. Music's Tags and Photos' Details docks live in `MediaWindow`.
- Changed inside `music_manager/` on the user's request: the Tags panel's Rating row is on its own line;
  "Obsidian notes" (TXXX:Obsidian Notes / Vorbis OBSIDIAN NOTES, one line of text) on the Extra tab, above
  Obsidian tags; the tag cache accepts versions 9 and 10, and Music reads the Library at start when the cache
  has none of it (`_fill_cache`).
  The Extra tab's Obsidian tag chips are 11px (editor.CHIP_STYLE, the user's request).
  And a hook in its right-click menu, `extra_menu_items(tracks)` (unused since 0.7.57: Trim is a top-bar button,
  `music.trim_action` placed by bars.music_bar after Volume, the user's request), for Media Manager's Trim (Ctrl+T):
  `trim.py` (no Qt: MP3 cut between frames + fades by lowering each frame's global_gain, never re-encoded; Xing
  header rebuilt; FLAC via ffmpeg) and `trim_window.py` (waveform with handles, preview copies); `MediaWindow.trim_song`.
- `scrub.py`: every timeline slider jumps to a click and follows a drag (a QProxyStyle per slider; Photos'
  VideoView is patched before Photo Manager's window is built).
- `photo_edit.py` (curves per channel, saved like Photo Manager's crop: tags copied with ExifTool, original
  to the Recycle Bin, HEIC → JPG), `edit_view.py` (EditView: split-line compare + Hold for Before; its sliders
  in `.panel`) and `photo_edit.Turn` = rotate/flip (also `android/core` Turn.kt), `edit_mode.py` (EditMode: the view as a page of Photos' stack, the sliders dock in the
  Folders dock's place, Details untouched; ←/→, Save/Cancel/Shift+E; "Same as last edit" = settings.last_edit).
  Photo Manager's right-click menu has one hook for it: `extra_menu_items`. Tray: `MediaWindow._build_tray`.
  "Save, keep editing" (EditView.save_kept / Ctrl+S = EditMode.save_key, a WindowShortcut on only while editing; a label
  shortcut on the same key is off meanwhile): saves, then reopens the saved file (save_in_photos(then=)) in Edit.
  Blur background (user's approved mock-up): `blur.py` (no Qt: U²-Net small, vendor/faces/u2netp.onnx via OpenCV DNN,
  from get-face-models.ps1; `Blur` = strength + `Stroke`s (Keep sharp/Blur, fractions of the upright photo); the
  background blurred on a downscaled copy, weighted so the subject leaves no halo) and `blur_tool.py` (BlurTool: B,
  brush [ ], Ctrl+Z, Enter, "Show what's sharp" wash). Saved like other edits (save_edit/save_print(blur=)).
  Edges slider (user's request, approved mock-up): Blur.edges (EDGES = 25, 0 crisp .. 100 soft) → `edge_sigma`
  (0.1%..1.6% of the longer side) softens the mask; phone: BlurEdit.edges/`edgeSigma`, JSON "edges", BlurPanel.
  Phone (approved mock-up): `core` Blur.kt (the same maths; SubjectFinder = ONNX Runtime, compileOnly in core, the PC JVM's
  in its tests, onnxruntime-android in app; u2netp.onnx in app assets, downloaded by android.yml, gitignored),
  Change.Edit.blur (SyncQueue blur JSON; Sync replays it on OneDrive's copy), EditIO.editImage(blur, finder) blurs the
  file upright, `SubjectModel`, EditScreen: Line.Blur → top bar "Blur background | Done", BlurPanel, PhotoView paints.
- Changed inside `photo_manager/` for the ✨ edited mark: `metadata.READ_TAGS`/`Meta.edited`/`EDITED_MARK`
  (EXIF ProcessingSoftware) and `grid.paint_flags` (draws ✨ bottom-right).
  And .af (Affinity) and .psd files: `media.DOCUMENT_EXTS`/kind "document", `thumbs.affinity_preview` (its "Thmb"
  PNG) / `thumbs.psd_picture`; double-click opens it in its Windows app (edit_mode `open_it`). Group by
  "Template size" (`grid.size_key`: PL first, SIZE_ORDER, other sizes, no size).
  And Group by "Subfolder" (`grid.scan_media`, GROUPS["folder"]) and each folder's own grouping
  (`settings.folder_groups`, `MainWindow.set_group`/`_show_group`/`open_folder`).
  And the week groups are the user's scrapbook weeks (`grid.album_week`/`album_week_dates`: Week 1 starts Jan 1,
  a first week under 4 days joins the next full week, the last ends Dec 31).
  And `preview.CropCanvas`: darker shade, green centre lines, snap to the middle, `nudge`/`centred`; and
  `open_external_selected` opens every selected file, the Open action also on Shift+X.
  And Details › Location (user's request, approved mock-up): `ui/location_panel.py` (PANELS "location"), Meta
  city/state/country/gps (READ_TAGS), `metadata.location_args`, `core/places.py` (From GPS: OpenStreetMap Nominatim,
  1/s). Android: Change.Location, `Jpeg.iptcText`/`setIptcText` (2:90/95/101), Xmp photoshop:City/State/Country.
  PC: saved places above the boxes (settings.location_places; right-click removes). Synced with the phone: whole list, later change wins
  (settings.location_places_changed ↔ companion.json places_changed; phone-places.json ↔ `PhonePlaces`, `check_phone_sets`). Android also: saved places beside Location (`AppModel.places`, prefs "places"; tap fills all three, ＋ saves, long-press removes).
  And the missing-data ! (user's request, approved mock-up): `grid.missing_data` (name not in the rename format, no
  keywords, no location; photos only), drawn by `paint_flags(missing=)`, hover = delegate `helpEvent`, View toggle =
  settings.highlight_misnamed, Filter "missing" (not in the print folder: `grid.MISSING_SKIP`, set by the shell). Android: `core` `missingData`/`renamePatternRegex`, `AppModel.missing`.
  And `core/meta_cache.py` (Bug 31): each photo's Meta kept by path + size + mtime in cache_dir()/photo-meta.json
  (PhotoModel.meta_cache: filled by set_meta, used by load_folder; set_meta returns whether anything changed, and
  _meta_loaded regroups only then).
  And `PhotoModel.with_subfolders` (0.7.152, the user's rule; set by the shell = photo_library.in_camera_roll):
  Camera Roll and folders inside it list their subfolders whatever the grouping (also in shell `_count_jobs`).
  And `ThumbDelegate.paint` skips hidden rows (collapsed groups): Qt repainted them in the top-left corner (Bug 30).
  And Details' empty lines take no room (`panels._hide_when_empty`: Preview's name/details, Date's parsed, Rename's example).
  And 0.7.46: Shift+P = `MainWindow.toggle_preview` (a WindowShortcut on the window, not the grid); MoveDialog puts
  recent[0] first; Date taken has no "Also set Windows dates" box (always set); Location's places in a FlowLayout.
  And keyword suggestions while typing (`ui/keyword_completer.py`, set in KeywordPanel.refresh); Android: chips under + Add.
  And Bug 35 (0.7.66): `ThumbGrid.photo_at` (the shown photo under a point, by visualRect) + `_make_sure` after Qt's
  press/release: a plain left click always selects that photo (Qt's hit test sometimes missed a group's first photo;
  not reproduced here, so this is a safety net; tests/shell/test_grid_click.py).
  And `PhotoModel.reverse` (the user's request, approved mock-up): the sort reversed, groups too ("No date taken"
  and undated photos stay last; grid.DATE_GROUPS). Its ↑↓ button = `reverse_sort.py` (ReverseSort, after the Sort box via
  bars; media.sort_reverse, like Sort one for all folders; a label view keeps its own view["reverse"]).
- Combine (0.7.82, the user's approved mock-up, option A; "Same as the page" became "Pick…"): `combine.py` (no Qt:
  `combine` side/stacked/grid, same height or width, never enlarged; grid = same height, rows of two, a lone one
  centred; `preview` small; `save` = "<first> - combined.jpg" beside the first, its EXIF upright) and `combine_mode.py`
  (SelectionOrder = the grid's selection order, CombinePanel in the Folders dock's place, CombineView in Photos'
  stack; Combine → save → Edit). Photos' top bar `photos.combine_action` (2–4 editable photos, bars), right-click
  "Combine…", shell `self.combine` / `photos.combine_photos`.
- `print_size.py` (Edit's 🖨 Print size: the user's External Editor crop presets + border macros as one tool; finished
  sizes at 600 DPI (+ 2x2/4x4 square, user's request: 1170/2340 px), an even 63 px border taken off the photo part, copies to settings.print_folder) and
  `layouts.py`/`layouts_panel.py` (Bug 37: a refresh asked for while reading is done after it, `_again`) (the Layouts tab with Details: pockets read from layout pictures in
  settings.layouts_folder + assets/layouts; fit against the week's print copies, or, inside the print
  folder, the grid group of the selected picture; the spread = `layouts.Plan`, "Layout plan.json" in the print
  folder: right page chosen, next week's left page = its back, locked). Print size's Week sets the copy's date
  (`print_size.week_date`). Bug 38 (0.7.83): names in these lists go through `layouts_panel.short`, and both docks hold
  their panel in `shell.scrolled` (QScrollArea), so a line that cannot wrap cannot lock the docks' width. Layouts = only "PL …" JPGs (`layouts.is_layout`: the album's page protectors);
  everything else in Digital Templates is a Photo Template (a card inside a pocket): one tab, grouped by the
  name's size (`size_group`, GROUP_ORDER; a PNG/JPG with a PSD's name anywhere in the folder is left out; `psd_layers`/`psd_spots`: a PSD's layers named "photo" are its photo
  spots; `TemplatesPanel`). Spread box (approved mock-up): `layouts.planned_missing` (Planned green ·· Missing orange), `ThumbStrip`
  = the week's print copies (`Week.paths`, date order; double-click = `show_in_grid`). Both tabs behind Details (`MediaWindow._behind_details`), refilled by a
  QFileSystemWatcher on settings.layouts_folder.
  `print_sheet.py` (no Qt: grid packing — every cut goes all the way across, the user's rule — on 8.5 × 11 at
  600 DPI, centred, never resized; one sheet, the rest left over; crop marks at both ends of every cut;
  a full cross at every corner where cuts meet, outside ones too (each piece keeps marks after any cut), MARK = 0.5 in,
  and every cut's line carried on out to the paper's very edges (0.7.57, the user's request: the cutter lines up on them); per-photo brightness; week labels in the margin (`week_labels`: Piece.label, a label view's name or the label, else Piece.week; the saved file is named `sheet_weeks` = what's printed, in week order); render/save) + `print_sheet_window.py` (Photos' 🖨 Print sheet, Shift+S; prints via
  QPrinter full page; marks print copies with XMP-photoshop:Instructions = metadata.PRINTED_MARK → Meta.printed,
  the 🖨 drawn by grid.paint_flags next to ✨; Photos' Filter → Printed / Not printed). Colour check:
  `colour_check_page` (swatches) / `colour_check_photos` (pieces of the sheet's photos), `colour_fix` (greys,
  browns by letter A–G), `to_printer` (the ICC profile, settings.printer_profile); `Pick`/`pick_fix`/
  `apply_fixes`/`colour_check` (colours picked with the eyedropper, settings.check_colours: Shade and Strength letters).
  Not built yet, on purpose: the half-width insert,
  dragging photos into pockets, and a pocket starting Print size with its size.
- 0.7.84 (approved mock-ups): Edit's rows via `edit_view.button_row`/`primary`/`separator`; a tool's save/undo/cancel
  buttons go bottom right through `EditView.tool_foot(name, bar, hint, items)` (shown while its bar shows; `_sync_foot`).
  Enter = Save and close. icons flip_h/flip_v/text/undo/cancel/save_on/save_close (`FILLED_PARTS`, `put(tint=)`).
  One Layouts tab: `layouts_panel.LayoutsTab` lays out LayoutsPanel's and TemplatesPanel's widgets (they have no
  layout of their own; shell `layouts_tab`, no Photo Templates dock). `PageView` draws a page's pockets
  (`layouts.assign` = the week's prints by shape; December Daily: DayFill.pockets); `FitList` + `HeadingDelegate`
  = fold-down lists as tall as their rows (the tab scrolls); LayoutsPanel.focus_changed → TemplatesPanel.set_focus
  (album size open: PL_PAGE 6x8 / the day page; `same_size`; badge "N empty pockets"); empty pocket → `open_size`.
  Bug 40 (0.7.85): `day_plan.size_in_name` = the LAST "<size> Border/No" (a copy of a copy), else the first size.
- `album_copies.py` (0.7.86, approved mock-up option B): AlbumCopies = the stems print copies in settings.print_folder
  (+ one level) came from (`originals`: "<stem> - <size> Border/No", a copy of a copy both); Photos' delegate.in_album →
  `grid.paint_flags(in_album=)`, `grid.draw_album` (blue ALBUM_COLOR, after the basket; changed inside photo_manager);
  watcher + every 30 s; photos inside the print folder aren't marked.
- `faces/` (Photos › 👤 People, the user's approved mock-up): `engine.py` (OpenCV YuNet + SFace, models in vendor/faces
  from scripts/get-face-models.ps1, bundled as faces/), `store.py` (SQLite in cache_dir()/faces.db: photos, faces,
  answers; `suggestions`: learned from one-face photos with the person's keyword, cosine ≥ 0.38, one person per face),
  `scan.py` (OneDrive Pictures, skips online-only files, keywords via its own ExifTool), `window.py` (People: background
  scans at start + every 30 min; PeopleWindow; Tag = keyword_args via photos.write_metadata). media.face_people.
  0.7.102 (approved mock-up): `show_me.py` = "Show me <person>" (PeopleWindow.pages page 2, for learned == 0): strip of
  `store.photos_with`, FacePicker (click a found face / drag a box), ShowMe.confirm → `engine.face_at` for a drawn box (detected
  again at DRAWN_SCORE, else the box itself) → `store.show` (table shown: person + embedding, survives rescans). suggestions
  learn from one-face keyword photos + yes answers + shown faces.
  0.7.105 (approved mock-up): People list right-click "Choose their face again…" = PeopleWindow.choose_again →
  store.forget_shown, `again` keeps Show me open (set_person(again=True) hint) until ShowMe.learned.
- `qr_print.py` (a video's QR print: 1200 px = 2 × 2 in at DPI, Print size's BORDER, segno, error "q"), `onedrive.py` (the
  PC's Microsoft Graph: device-code sign-in, DPAPI-protected onedrive.dat in config_dir, `share_link` = anonymous view
  link), `qr_window.py` (SignInDialog, `make_qr`; Photos' right-click on one video via bars' extra_menu_items, and the
  top bar's QR code button `photos.qr_action`, on for one selected video: no right-click needed, the user's request).
- `books/` (Books, the user's approved mock-up; like Movies & TV): `naming.py` (no Qt: BookInfo, reading patterns
  `read_name`/`compile_read` with {title} {author} {series} {number} {year} * ? #, DEFAULT_READ; `make_name` drops
  empty fields with their separators, numbers 02), `info.py` (EPUB OPF: dc:title/creator/date, calibre:series or
  belongs-to-collection, cover; PDF via QtPdf: Title/Author (not its date), first page as cover), `files.py` (Book:
  inside first, else the name — the user's choice; `reading` = the new-name pattern tried first, so a renamed book
  reads back the same), `window.py` (BooksWindow, NamesDialog = ⚙ › Book names…, PlanDialog).
  0.7.80 (user's choice: in the table, into the book): Title/Author/Series/Year cells edit on double-click (EDITABLE,
  `_edited`: the row's shown details written, book.inside set at once so quick edits chain) → `edit.py` (no Qt:
  `update_opf` (default namespace kept, opf: for attributes; authors aut only, EPUB 3 refines; Calibre series +
  belongs-to-collection), `write_pdf` (pypdf: /Title /Author + /Series /SeriesNumber /Year), copy then os.replace;
  `split_series`). PDFs read with pypdf (`info.pdf_info`); covers still QtPdf. Settings book_folders,
  book_seen ("● N new": shell `book_watch`/`new_books`, watch.scan(lister=)), last_book_move, book_pattern, book_read.
- `columns.py` (0.7.81, the user's request, approved mock-up): `Columns` = show/hide a table's columns (right-click the
  titles, ⚙ › Columns via `add_to`; first column always shows; hidden kept by name: media.book_hidden / movie_hidden).
  Music had its own right-click (`_header_menu`, saved in its header state); bars `_music_columns` = its ⚙ › Columns.
  Photos has no columns (a thumbnail grid).
- Folders list: `shell.SECTION_GAP` = 30 px above each section heading after the first (approved mock-up A, 0.7.67; 14 → 30
  in 0.7.100, the user's request).
- `folder_counts.py` (approved mock-up): the Folders list's item counts (shell COUNT_ROLE, drawn small by
  `FolderList._paint_counts`; counted in the background like each part lists; label views by Photos' meta cache: photos never read not counted; none for searches).
- `autorefresh.py`: new files show without F5 (watcher + every 30 s; Photos' own sync_folder, Music/Movies reload only
  when the file list changed, Music not while editing). Photos' `PhotoModel.load_folder` keeps unchanged files' Items.
- `updater.py`: in-app updates (the user's choice: automatic, with a note). Frozen app only: 15 s after start + daily,
  GitHub releases/latest → tray note (`shell.tray_note` says which note a click is about) + tray "Update to X"; the zip is
  unpacked to %TEMP% and `update.ps1` waits for this PID, robocopies over the install folder, restarts.
  Android: `Updates.kt` (newest android-* release via `core` `newestPhoneRelease`, daily; APK to cache → FileProvider
  `.updates` → installer; REQUEST_INSTALL_PACKAGES), `UpdateNote` under the grid's top bar, Settings › Updates.
  Android releases are made with --latest=false so releases/latest stays the PC's.
- `autostart.py`: Start with Windows (user's request; on by default): HKCU Run "Media Manager" = exe --tray, rewritten at
  every start (frozen only); `--tray` starts hidden in the tray (app.main); tray menu toggle = media.start_with_windows.
- `icons.py`: the line icons (the phone's drawings, SVG paths drawn in the theme's text colour, redrawn on a theme
  change; `put`, `Watcher`: right-click menus get icons by item name, `MENU_ICONS`). Bars (user's "Option B"): own actions
  icon + word, shared ones icon only (`bars.label_as`/`line_icons`); FolderButton = folder icon ▾, path on hover + atop its menu.
  Details › Labels' None button = the eraser icon (set by the shell).
- `photo_views.py`: Photos' label views (user's approved mock-up): a label saved as a Folders-list entry ("view:<id>",
  media.photo_views: folder, label, own group/sort); `PhotoViews` wraps photos.open_folder/set_group, its label test
  is `photos.view_passes` (in bars' search filter); the folder's own Filter/group/sort come back on `leave`.
  In the Folders list each has a bar in its label's colour (shell BAR_ROLE, drawn by FolderList.paintEvent; approved mock-up).
  0.7.65 (user's request): a view shows its label's photos from EVERY folder: `label_index.py` (no Qt: LabelIndex
  over `PhotoViews.roots()` = faces.scan.pictures_folder + print_folder + views' folders; label from Photos' meta cache,
  else ExifTool -XMP:Label once, kept in cache_dir()/photo-labels.json; online-only skipped); `PhotoViews.look` (at
  show + every 30 min, background), shown as `common_folder(roots)` (`self.where`); Photos' grid lists it via the
  `PhotoModel.listing` hook (`PhotoModel.scan`, also used by sync_folder). Folders-list counts for views = index.count.
  0.7.68 (user's choice): roots = Camera Roll (a favourite of that name, else OneDrive Pictures › Camera Roll) + the
  print folder only. The user's rule: a labelled photo is for its label's album, NOT regular Project Life —
  `photos.label_of` (PhotoViews: meta cache, else the label index), `layouts_panel.labelled`; LayoutsPanel's
  selected_group/week_prints(skip=) and TemplatesPanel's week cards leave labelled photos out, except inside a label
  view (photos.view_passes set: its photos are the album's).
  0.7.69 (user's choice): the print folder (and its folders) opened as a folder hides labelled photos:
  `photos.hide_labelled` (set by PhotoViews._plain in its open_folder wrapper; bars' search filter applies it).
  0.7.71: `PhotoViews.copied(dest, label)` (edit_mode's Print size done, template_fill_window's card done) notes the
  copy in the index and syncs the shown view; `soon` timer = look() every LOOK_WHILE_SHOWN_MS (60 s) while a view is shown.
  Bug 36 (0.7.75): collapsed groups — shell `_remember_collapsed` keys a view's list "view:<id>|<group>" (was the shared
  folder underneath); `_apply_group` calls `photos.restore_collapsed` (set by the shell) after its `_show_group`.
  December Daily (approved mock-up): a view whose name has "December Daily" → group "day" + `grid.PhotoModel.every_day`
  = 12 (empty GroupHeaders for missing days, `GroupHeader.empty`, drawn orange EMPTY_DAY "nothing yet"; year = most of
  its photos', `month_days`) and `december_daily.DayStrip` (in the grid's top viewport margin; boxes wrap to 2 rows; no title line since 0.7.72,
  the user's request).
  0.7.73 (user's request, approved mock-up without its tick): right-click a day's box = mark it done by hand (physical
  cards): view["done_days"] (ISO dates), DayStrip.view/marked/mark/state_of (drawn full green), header note "marked done".
  Planned by day (approved mock-up): `day_plan.py` (no Qt: the album page (view["page"], "6x4") and its page protectors
  PAGES, `fill_day` = the day's prints into pockets by the size in their names, DayFill full/started/empty) +
  layouts.Plan.days (day_left = the back of the day before's right, locked); DayStrip counts pockets, sets
  GroupHeader.note/started, `changed` → shell `_day_changed` → LayoutsPanel `_fill_day` / TemplatesPanel `set_day`.
  0.7.67: a photo with no size in its name fills a pocket of its shape (`fill_day(shape_of=)`,
  `december_daily.photo_shape`: PIL header + EXIF orientation, cached, online-only skipped); LayoutsPanel's week
  read finishing after the day view opened no longer puts the week's prints in the day's strip.
- `template_fill.py` (no Qt: Placement (zoom, cx/cy), `crop_box` = cover, `fits` (by count only, the user's choice: any photo in any spot), `first_placements` by shape,
  `save_card` = "<template> - MM-DD-YYYY.jpg" at 600 DPI × the name's inches, photo 1's date + label) and
  `template_fill_window.py` (FillView/Canvas/PhotoStrip, FillMode = a page of Photos' stack like Edit; approved
  mock-up). TemplatesPanel: `set_selection` (shell `_chosen_photos`), fit lines, Fill button, `fill_requested`,
  week's cards (`layouts.card_of`).
  Since 0.7.56 (user's approved mock-up): `template_layers.py` (no Qt: psd-tools (+ scipy for its effects) cuts a PSD
  into pieces bottom to top — "slab" = ordinary layers flattened, "spot" = a photo spot cut to the spot layer's own alpha
  (tilted/round spots, banners above photos), "text" = a live text layer (TextInfo: font, size, colour, tracking, caps,
  leading, alignment; its own picture used until changed) — cached in cache_dir()/templates; PNG/JPG = one flat slab) and
  `template_paint.py` (QtGui: `paint` for screen and saving alike, `render`, `text_areas`/`find_family` = the PSD's font
  on this PC). The Fill view: Edit's Print size row (size, White border, Week; frame on the card, dragged to move),
  TextPanel ("Text on this card"), "Open in External Editor" + ▾ Open with… (`open_with.py`; no program named in the app: the user's request, 0.7.87). Save card = a print copy:
  `make_card` renders at the print's pixels, `print_size.make_print`, `template_fill.write_card`
  ("<size> - <template> - MM-DD-YYYY.jpg"; `card_of` ignores the size). `print_size.week_choices`/`week_range` shared
  with Edit. 0.7.74 (user's request, approved mock-up): `date_choice.py` adds "Choose a date…" to both Week lists
  (add_choose: QCalendarWidget, no week numbers, album's first weekday; data "date:YYYY-MM-DD" → chosen_day/on_day =
  the copy's date taken, photo's time kept, else noon; not saved as last_print_week). TextStep gained tracking/caps/leading.
  Since 0.7.59 (approved mock-up): a text's box moves (drag) and its width changes (side handles; Canvas.text_box_rect,
  _drag_box); pictures put on the card = FillView.extras (card_edit.PictureStep, boxes as fractions of the template;
  ＋ Add picture…, drops from Explorer, a strip photo dropped outside the spots), drawn on top by
  template_paint.draw_pictures (paint/render `extras`), PicturesBox ("Pictures on this card"), make_card(extras).
  0.7.88 (approved mock-up): "Layers on this card" = `LayersBox` in TextPanel under its list (FillView.base_layers =
  the template's pieces, .layers = `template_layers.without(path, base, removed)`: the slabs holding removed parts
  composited again from the PSD, cached as slab<n>-<tag>.png/json; Layers.parts (Part: name, box, layers = places in
  psd.descendants(); a parent group's layers = one part; part<n>.png thumbnails via topil), slab_layers, slab_files;
  VERSION 2). remove_part/bring_back/Ctrl+Z (removed_order), hover_part → Canvas outlines Part.box.
  0.7.89: texts in the same list (keys ("text", n) / ("part", n); FillView.remove/bring_back; removed_texts = the step
  before, the step emptied: no box, not clickable, its edit hidden). Bug 41: PhotoStrip setGridSize. Bug 42: FillMode's
  save reads the card's tags (`photos._load_meta`); a labelled card isn't in the week's regular cards (the user's rule).
  0.7.90 (user's request): Edit's Text tool foot has Done (`CardTools.done_text` = close_tool; Enter too).
  0.7.91: Print sheet's ☀ starts ticked for every photo (`_brighter_of`: own amount, else print_brighter_last, else
  BRIGHTER; the user's request). Bug 43: `printer_setup.save_as_default` (SetPrinter level 9 = the user's Windows
  default for the printer, after the dialog) + `_log` → cache_dir()/printer.log.
  0.7.92 (approved mock-up): Print sheet's Waiting list + 📌 Must print: `Piece.must` (print_sheet: sorted first,
  `_fill` takes a must piece first, `_best_pack`/arrange keys count must first); window `_pin_button`/`_thumb`/
  `_waiting_row` (`_WaitingRow` drags WAITING_MIME → SheetView.pinned → `pin_path`), pin disc on the sheet, note
  when pinned ones are left out.
  0.7.93 (approved mock-up, Reset = small blue button): prints dragged between a week's pockets: `layouts.assign(placed=)`
  ("<page>:<pocket>" → file name, shape checked, rest by date), `placed_of`, Plan.placed/place (week entry "placed";
  `choose` clears this and the next week's); PageView movable/shape_of/dropped (POCKET_MIME, `_drag_print`, hover blue
  FITS_COLOUR / red WRONG_COLOUR), ThumbStrip drags too; LayoutsPanel drop_print/reset_order/reset_btn/`filled`.
  Not for December Daily days. TemplatesPanel's "selected" box hidden (user's request; widgets kept for its logic).
  0.7.94 (user's choice): Edit's TextBox.picked: `_open_text` → `_start_text(picked=True)` = box focused, not its
  edit; `keyPressEvent` arrows → `nudge` (screen px, Shift 10), a printable key → `type_in` + the letter, Esc →
  add_text; the edit's FocusIn ends picked. (Fill's text boxes unchanged.)
  0.7.95: the user saw Print size close by itself (not reproduced: no timer/refresh calls cancel_crop or load):
  `edit_view._log_close` notes each Crop/Print size close with its call chain in cache_dir()/edit.log.
  0.7.96: DayStrip.mark folds/unfolds the day's group (`_fold`); TemplatesPanel.set_focus no longer opens only the
  page's size; People button lit NEW_COLOUR (shell show_count, "mm_lit"); faces PAGE 50, "Save choices";
  "Insert"/"Open" labels; Photos bar order in bars. Bug 44: LayersBox names = `_Elided`, no sideways scroll.
  0.7.97 (approved mock-ups): Print sheet's Colour for printing = Piece.warmth/tint/contrast (+ brighter; `colour`),
  `print_sheet.coloured` (Edit's Adjustments: yellow/red/contrast/brightness), `colour_words` (the chip and the
  sheet's badge); window `_colour_box` (COLOUR_SLIDERS, Reset, Same for every photo), settings.print_colour
  (path → 4 ints; else the old print_brighter / print_brighter_last), saved by `_save_soon`/close. Layouts tab's
  Album page box (LayoutsPanel.page_row/page_box, `set_page`): media.pl_page (`pl_page()`, PL_PAGE = default) or
  the shown December Daily view's "page"; day_plan.PAGE_SIZES + 9x12.
  0.7.105 (user's request): bars' photo search = "Search…", each word in the name OR a keyword (meta.keywords).
  0.7.98 (approved mock-ups): Photos' Library = `photo_library.py` (KEY "photo-library" in the Folders list, moves
  like any folder; root = media.photo_library_folder else faces.scan.pictures_folder; shown by
  PhotoViews.show_library like a label view, its settings media.photo_library; listing = scan_media(subfolders) +
  online-only set → PhotoModel.skip_reading: no thumbnail, PhotoViews' _read_meta wrapper dates them by name/mtime).
  Group "yearmonth" changed inside photo_manager's grid: GroupHeader.year/parent/shown, year header YEAR_BIGGER/
  YEAR_EXTRA, months as big as weeks, a folded year hides its months. Folders-list dividers: shell DIVIDER keys
  kept only in media.folder_order (add_divider/remove_divider, NoItemFlags, drawn by FolderList.paintEvent).
  Bug 45 (0.7.99): grid._sort_items sorted by date_taken.timestamp() — Windows raises OSError Errno 22 before 1970;
  now (0, naive date) / (1,). panels `_from_timestamp` guards Modified / rename "file_modified" (changed in photo_manager).
  Bug 46 (0.7.101): `meta_batch.py` wraps photos._meta_loaded: a tag chunk's regroup waits (`wait_ms`, 1.5–8 s by photo
  count; at once when bg.pending is 0), so 40k photos aren't ~400 model resets (the grid flashed with groups folded).
  Bug 47 (0.7.103): Qt's Batched layout (grid's batch 300) stopped part way / overlapped headings with most rows hidden
  (32k photos, years folded): the shell sets photos.grid to SinglePass (~1.5 s for 32k unfolded, under 1 s folded).
  Bug 48 (0.7.104): the delegate's sizeHint read index.data(ItemRole), which requests the thumbnail, so a single-pass
  layout queued all 32k (the Library click took ~50 s); sizeHint reads model.rows directly (changed in photo_manager).
  Bug 49 (0.7.106): writes waited behind ~320 queued tag-read chunks on photos.bg (one thread): workers.Background.run(priority=)
  and _load_meta's chunks at -1 (changed in photo_manager); meta_batch.saver saves the meta cache every 60 s.
  0.7.107 (approved mock-up, cards; without Preview, the user's request): panels.Section = a card (QFrame card="true",
  header = title QLabel, summary on the right from `_summaries` / DatePanel.summary / RenamePanel.summary; never collapses,
  collapsed_panels unused). Date/Location/Rename: labels on the left (`_form`, `_muted`, `_row`), result lines (`_few`)
  instead of the preview tables (rows kept in .rows; preview_rows reads them). Location: chips, the last-used place first
  (`_use_place`/`_add_place` put it first). Rename.foot = … [blue primary Rename]. Styles in
  main_window STYLE (card, cardTitle, primary, chip). Folders: FolderList.cards (one rounded card per section, CARD_* and
  ITEM_MARGIN in shell; an "end" item gives the last card room).
  0.7.108 (approved mock-up): keyword rename = `keyword_rename.py` (no Qt: `find` in Photos' meta cache entries, trusted
  only while size+mtime match; `unread` counts photos under `roots_for` (Library + favourites) not in the cache;
  `renamed_list`/`rename_in_sets` merge) + `keyword_rename_window.py` (RenameKeywordDialog: chunks of CHUNK on photos.bg,
  meta cache + model updated (`_saved`), Stop; sets/People (face_people + `Store.rename`) only when every photo is done).
  Hook inside photo_manager: KeywordPanel.rename_keyword (set by the shell = MediaWindow.rename_keyword) adds the
  right-click item on keyword buttons and "Other keywords" chips (`_chip_menu`).
  0.7.109 (the user's request): `reading_status.py` (ReadingStatus wraps photos._load_meta/_meta_loaded, after MetaBatch:
  total/done per model.generation; a permanent QLabel on the right of Photos' status bar; online-only = skip_reading).
  Date's Set / Set from name and Location's From GPS are primary (blue) buttons too (changed in photo_manager).
  0.7.110 (the user's order): top bars — Photos View, Edit, Convert, Open | Combine, QR code, Steam | People | Print;
  Music Convert, Volume, Trim | Keep; Movies Rename for Plex | Play; Books Rename by pattern (Open off the bar, its
  Return shortcut kept). In each, the spacer now comes right after these, so the shared icons and the rest sit right.
  0.7.111 (the user's request): main_window STYLE `Sidebar QPushButton, Sidebar QToolButton` = one rounded shape (grey;
  primary blue); colour swatches (property swatch) and autoRaise ⌨ kept as they were. No Move to… in Details (shell
  move_btn gone; the top bar's Move = move_selected).
  0.7.112: Details buttons padding 3px 8px (tool buttons 6px) and DatePanel's template combo min 3 characters, so the
  panel fits on Windows (test_details_width). Movies' columns all Interactive, the last stretches (Name was Stretch).
  0.7.113 (approved mock-up): Movies' Posters view = `movies/poster_view.py` (PosterView = a QListView in IconMode on the
  table's own model + selection model, so sort/search/actions are shared; PosterDelegate 150×225 + "Title (Year)" =
  LABEL_ROLE; PosterLoader: lazy, Background(1), gen per folder) + `movies/posters.py` (no Qt: `poster_for` = Plex's local
  pictures, `frame_for` = ffmpeg frame in cache_dir()/movie-frames, online-only skipped). media.movie_views (folder →
  "posters"). MoviesWindow.stack = split | poster_view | page; Shift+P = `toggle_page` (the player widget `right` moved
  into the page and back), Esc/←/→ (`step`) on the page; in Posters, Play opens the page.
  0.7.114 (the user's request): bars.FLAT_BAR styles QToolBar::separator (a stylesheet on the bar left separators blank).
  Movies' View drop-down `view_btn` (far right, like Music's layout_btn): Show List/Posters + Sort by + Reverse order;
  media.movie_views[folder] = {"mode", "sort", "desc"} (`_view` reads 0.7.113's plain "posters"; `_keep`; header
  sortIndicatorChanged → `_sorted`, saved only when it changed).
  0.7.115 (the user's request): no Library check-up: shell keeps music.checkup hidden (its `show` a no-op, so Music's
  `_folders_moved` can't bring it back); the Selected dock = now_card only.
  0.7.116 (approved mock-ups "uniform" A–L): `cards.py` (Card = panels.Section's look, Cards = a panel styled by
  main_window STYLE with "Sidebar " → "Cards ", Segmented switch, FollowShown). Folders: shell GROUPS plain names,
  CARD_INSET 8, ITEM_MARGIN 14, counts right-aligned in COUNT_ROOM; `titled(dock)` = every dock's bold title; D =
  `_KeepWidth` (Folders' width noted only while the mouse drags it) + `_hold_folders` after each switch. K: Details
  and Layouts are ONE dock (photos' details_dock; widget = shell.side QStackedWidget [details_scroll, layouts_tab],
  title bar = side_switch, media.details_page; no layouts_dock any more; `show_side`/`layouts_shown`). L: LayoutsTab
  lays the parts in Cards; heading/waiting/cards labels stay hidden in their panels, `_mirror` puts their text in
  the cards. E–H: `music_details.py` (MusicDetails moves TagEditor's widgets into cards, tab bar hidden behind a
  Segmented, Rating its own card; `art_card` + `_Square` cover). Changed inside photo_manager: Sidebar margins 8,
  spacing 10. I/J: Movies prev/next (step) at Music's sizes; Movies/Books `summary` (left) + `status` (right).
  Folder display names (the user's request): media.folder_names, `display_name`/`rename_entry` (right-click
  Rename… for any entry without its own: Music folders/searches and label views keep theirs).
- 0.7.117 (the user's request: like Music's saved searches): saved Photos filters = media.photo_views entries with
  "kind": "filter" (folder or "library", filters (sets as lists: `filters_to`/`filters_from`), search, group, sort,
  reverse). `PhotoViews.show_filter`/`save_filter`/`update_filter`; `photos.search_box` (set by bars); Filter menu's
  "Save as a folder…" added on aboutToShow (shell `_filter_menu_save`); no count and no colour bar for them.
  0.7.118 (the user's request): the Spread card's verdict is one line (no word wrap, min width 1: cut off, never wider).
- `settings_sync.py` (0.7.119, the user's request: one setup for every PC, e.g. the laptop): no Qt. Each PC writes
  OneDrive\Documents\Phone\Media Manager\PC settings\<PC>\settings.json = every setting with the time it last changed
  there (stamps + hashes in config_dir()/settings-sync.json; first sync = time 0). `Sync.start` (app.build_window,
  before the parts load) takes per key the newest other PC's value (LOCAL keys never: windows, docks, volumes,
  printers, tool paths); first time with another PC's copy asks (`app._use_other_pc`; a PC with no settings takes all);
  before-sync/ keeps the overwritten file; import .txt lists joined. Paths under OneDrive ↔ {OneDrive}/{onedrive}/
  {OneDrive/} (`to_shared`/`from_shared`). Shell `start_settings_sync`: every minute saves the parts' settings and
  `send`s; `pending` → tray note "Settings changed on X" → click = restart (app property "restart", app.main Popen).
  Same release: no tray notes for new videos/books (the user's request: the Folders list's highlight is enough).
  0.7.120: updater.check falls back to …/releases/latest's redirect (`from_page`: tag → the zip's address) when the API
  fails (403 rate limit); `reason(error)` is shown in "Couldn't reach GitHub…" (the user saw it, cause unknown).
  0.7.121 (the user: BaoBao still asked for every setting and wouldn't open): Sync.start takes everything from ONE PC
  (`source`) when asked (`take_next_start`, tray › Use settings from another PC… = shell `use_other_pc`), when this PC
  never set up (`_has_folders`), or on first meeting a PC (not in `seen`) whose time-0 settings differ (asks;
  `_differs(unknown_only)`). Panels (window_state, dock_sizes, column_state…) now shared. Shell wraps
  music.open_settings: first_run = a status message, never the blocking box.
- 0.7.122 (the user's requests): accent #4a9e98 everywhere the blue was (theme DARK highlight + every theme's Highlight in
  both copied theme.py's apply_theme, #3b6fc4/#4c8dff/#4f8fe8 → #4a9e98, links #7cc6c0; changed inside photo_manager/
  music_manager too; meaning colours kept: Blue↔Yellow slider, hue swatches, JPG badge). Details one width:
  shell DETAILS_KEY ("media-details") for details_dock AND tags_dock (`_width_key`, `_KeepWidth` on both,
  `_hold_folders` holds them, never under Photos' need). music_details hides editor.heading for good.
  `missing_tags.py` (MissingDelegate on music.table: Review views, TAG_KEYS cells empty → NEW_COLOUR see-through).
  `column_widths.py`: FitLast (the last shown column shrunk so the header never passes the viewport; on resize/show/
  model changes) on Music's table + albums, Movies, Books; Keep = widths by column title in media.column_widths
  (Movies/Books), Music's own header state + album_columns saved a second after a drag (`save_music`).
  0.7.123 (the user saw Details shrink then jump back at each switch): show_kind `_pin_widths` (setFixedWidth on Folders,
  Details, Music's Details at their one width) before the switch; `_unpin_widths` in _hold_folders(done=True). test_no_jump.
  0.7.124 (the user's request): `day_plan.short_date` ("Dec 20"; June/July whole) in the Layouts tab's day heading,
  "<day>'s prints and cards" and its right-click menu.
  0.7.125 (the user's request): Print sheet's `next_sheet_btn` ("▶ Next sheet (N waiting)", shown by `_offer_next` after
  print_to/save_sheets while `leftover`): `next_sheet` drops the sheet's pieces and arranges the rest.
  0.7.126 (approved mock-up): Print sheet's foot = edit_view.button_row [Close | Save sheet, Next sheet | Print (primary)];
  side = cards.Cards: On this sheet, Colour for printing (`_colour_box` = a Card), `check_card` (Colours to check, kept
  across `_fill_side`), Waiting; page_label hidden; profile "None". SIDE_WIDTH 410 (Windows needed 404 with the cards).
  0.7.127 (the user's request): People list right-click "Remove <name> from People…" = PeopleWindow.remove_person (off
  media.face_people only; keywords, answers and shown faces kept).
  0.7.128 (the user's choice B): DayStrip boxes = `december_daily.box_layout` (across the width, BOX high, WEEK_GAP after
  each album_week end, per year; fewest even rows keeping boxes ≥ BOX). `obsidian.py` (no Qt; the user's request): vault =
  media.obsidian_vault else ~/Documents/Dashboard; `people` = stems (lower case) of notes tagged #people (inline or front
  matter, #people/… too; mtime cache); People.refresh → `from_obsidian` adds them (`add_people`), not media.face_removed
  (remove_person adds there, _learn takes out).
  0.7.129 (approved mock-up): `song_notes.py` (no Qt: FILL_INS, `values` from tags.read details, `fill` {{name}} (unknown
  kept), `note_name`, `make_note` = vault/folder/<name>.md from the template or DEFAULT_TEMPLATE, never overwritten) +
  `song_notes_window.py` (SongNotesDialog = Music ⚙ › Obsidian song notes… via bars; `install` wraps music._after_keep →
  `notes_for` the kept files; status message). media.song_notes_on/_folder/_template/_name (paths relative to the vault).
  0.7.130 (the user's request; changed inside photo_manager): DatePanel.current hidden for good, `_update_parsed` shows
  only "Can't read that date".
  Bug 50 (0.7.131): the app froze at start (People.refresh read the vault on the window's thread; OneDrive online-only
  notes download): the vault is read in refresh's background thread (`_vault_people`, relay.found → from_obsidian(found));
  obsidian.people skips online-only notes, notes > BIGGEST, stops after MOST_NOTES, skips node_modules. Only the vault's
  Reference/People folder is read when it's there (`people_folder`, PEOPLE_FOLDER; the user's).
  0.7.132 (the user's request): PeopleWindow._update lists face_people A to Z (casefold); the setting keeps its order.
- Cards from Obsidian (0.7.133, the user's approved mock-up, A + B): `card_notes.py` (no Qt: the vault's
  Hobbies/Digital Craft Supplies notes (~17,000; media.card_notes_folder else `folder_of`), only front matter
  (`properties`, HEAD bytes): Image = wikilink to a picture found by name anywhere under the folder (Images),
  Type/Size/Colors/Themes/Project lists, Brand, Kit, Project = [[album]], Date = the day (a week: any day in it);
  `Cards.read` = os.scandir (stats free on Windows, kept in .stats for the grid's listing: no stat on the window's
  thread), cache_dir()/card-notes.json by size+mtime, online-only notes skipped; `passes` (OR within a property,
  AND across; words in title + values), `facets`). `card_library.py`: CardLibrary = Folders entry LIBRARY
  "Card library" shown through PhotoViews like the Library
  (views `_start`/`leave` wrapped; view dicts media.card_views with "cards"/"library", their filters); grid
  listing from the cards, skip_reading = online-only pictures; `photos._read_meta` wrapped: a card's Meta = the
  note's Date only (pictures never read by ExifTool; that Meta lands in Photos' meta cache); view_passes +
  `photos.search_text` (hook added in bars' search) = the notes' values. FilterPanel (Card "Filter": chips CHIPS,
  drop-downs DROPS, Clear) = shell.side's page 2: while Card library is shown the switch reads Details | Filter
  (shell `cards_side`, `_cards_side`, show_side(1) → the panel; media.details_page untouched).
  0.7.134 (the user's requests): no PLANNED entry (finished cards live in Project Life's weeks/days); chips =
  card_notes.OPTIONS (the user's Meta Bind lists), one per option, whole, in order (+ values sharing no piece with
  any option); a chip finds every card with ANY of its `pieces` (split at "/" and "&", "n/a" whole; `chip_pieces` ∩
  `card_pieces`, SPLIT keys; Project/Brand/Kit whole: the user's rule); 0 = disabled; notes tagged
  #archive (obsidian.tagged) left out (Card.archived; cache VERSION 2).
  0.7.135: `photos.showing_cards` (True while Card library is shown) → LayoutsPanel.selected_group returns None, so
  its cards aren't taken as a mini album's prints (the user saw 16,332 "Waiting in Project Life").
  Read at FIRST_READ_MS, every 30 min, on show, right-click "Read the card notes again" / "Card notes folder…".
  0.7.136 (the user's request): Layouts' "From Obsidian" card (obsidian_card, cards_changed, planned_for) removed.
  Bug 51 (0.7.137): one-line comma lists ("christmas, disney") were one value = duplicate chips: card_from splits
  SPLIT keys at commas, `_clean` (_ODD_SPACE: NBSP/narrow spaces and their mis-decoded "â€¯"/"Â"); cache VERSION 3.
  0.7.138 (approved mock-up, without its top Filter card): FilterPanel = one cards.Card per CHIPS key + one for DROPS
  ("Brand & Kit"), made by refill (`_card`); header Clear per card (`clears`, `_clear(keys)`, shown by show_counts);
  0-count chips hidden (kept while chosen); Themes A to Z, n/a last.
  0.7.139 (the user's request; they chose "every group it has"): Sort/Group by ARRANGE (type, size, colors, themes,
  brand, kit) = combo data "card:<key>" added to photos.sort_combo/group_combo by CardLibrary._arrange_items while
  shown (taken out on leave); `_group_of`/`_sort_of` via hooks changed inside photo_manager's grid: PhotoModel.group_fn
  (an item in several groups: rows repeat it, `rows_of`/`row_groups`/`row_hidden`, extra["groups"], items deduped),
  sort_fn; apply_hidden by row, select_paths picks a shown row, selected_paths deduped, thumbs/meta repaint every row.
  card_notes.chip_order (= the Filter's order) / chips_of; headings capitalised (`_shown`).
  Bug 52 (0.7.140): Print size refused a Camera Roll photo's copy ("This card lives in your Obsidian vault": save_print
  checked its folder). Now protect.folders = CardLibrary.protected_folders (the Images folder only, the user's rule;
  else the notes folder), save_print/save_edit(copy_to) never check the destination: copies are new files under free
  names (`protect.made`: their tags may be written wherever they are). The user: a copy should always be saved.
  Bug 53 (0.7.141; changed inside photo_manager's grid): grid.NOT_KEPT date sources ("name" = PhotoViews' online-only
  stand-ins, "card note" = Card library) are never put in the meta cache (set_meta) and ignored when found there
  (load_folder). Not done: skipping the re-read of known files — Photo Manager writes tags with -P (mtime kept), so
  size+mtime can't prove a file unchanged (another PC's change via OneDrive would never be read).
  0.7.142: the user still saw it. `open_log.py` (OpenLog, installed by the shell after Card library: wraps
  photos.open_folder, model.load_folder/regroup, photos._meta_loaded) writes cache_dir()/open.log for SEEN_S after an
  open: known/not known (why), each regroup + caller, each changed date/label. Diagnostic only.
  Bug 54 (0.7.143, the user's rules): CardLibrary.copy_edits_to = protect.protected(path) only (Images; any photo
  under the notes folder had become a copy); `journal_folder` (photos.journal_folder) = the print folder: Edit's
  steps (text/picture) on any photo → a " - journaled" copy there (save_in_photos; none set: beside it, as before).
  print_sheet.looks_like_sheet (name, else a JPG of PAPER pixels) for open_print_sheet's saved-sheet reprint.
  0.7.144 (the user's request): saved sheets open PrintSheetWindow(saved=True) (print_saved_sheets gone):
  print_sheet.saved_sheet = Sheet(saved=True) with one full-page Placed (render: the picture + coloured/fixes only;
  crop_marks/week_labels none); no arrange/turn/save/📌/paper used; _colour_of starts at 0; print_to marks nothing.
  0.7.145 (the user couldn't see them): SheetView's colour_words badge = white text on a dark pill (black 170 alpha).
  0.7.146 (approved mock-ups): Print sheet card "Adjustments", COLOUR_SLIDERS shown brightness, contrast, saturation,
  warmth, tint (COLOUR_KEYS = Piece.colour's order: brightness, warmth, tint, contrast, saturation); Piece.saturation
  → coloured(sat_all); colour setter takes 4 or 5 (old settings); no end words (tooltips), SLIDER_GAP. Edit:
  edit_view.SLIDERS = brightness, shadows, highlights, contrast, sat_all ("Saturation"), yellow ("Warmth"), red
  ("Tint"); panel = cards.Cards with Card "Light & colour" (+ Pick white/Same as last edit), "Detail", "Saturation by
  colour" (sat_red…sat_pink); `_big_rows` = one grid line per slider (tick, name, slider, value, ↺, A; no A for sat_all).
  Bug 55 (0.7.147): Edit's panel stayed under Folders with the grid shown: shell `_photo_page` (photos.stack
  currentChanged) closes Edit/Combine whenever the grid shows (edit.leave / combine.leave(back_to_grid=False), docks
  hidden); after restoreState both docks are hidden and Folders shown. The route the user hit wasn't found.
  0.7.148 (the user saw no change on paper): print_sheet.STRENGTH = 2 (coloured: a notch = 2 of Edit's, capped ±100);
  Brightness slider −50…50; BRIGHTER 21 → 11 (the same look). test_sliders_change_the_printed_sheet.
  0.7.149: Card library's Sort/Group "Card size" (ARRANGE_TITLES; Photos' own "Size" = file bytes, the user mixed them
  up). Colour labels allowed on cards (the user's request): protect.label_only(args) (Label= alone, + Labels' None
  clears) → safe_write writes it and calls protect.labelled → CardLibrary._labelled = media.card_labels (picture name
  lower case → label; synced); CardLibrary._meta gives it to the card's Meta.
  0.7.150 (the user's request): bars' `photos.note_action` "Note" (icon "note") right after Open, visible only while Card
  library is shown (CardLibrary._note_button in show/leaving/starting) → photos.open_card_note = CardLibrary.open_note
  (note_of(selected picture) → QDesktopServices obsidian://open?path=<the .md>).
  Bug 56 (0.7.151): label views (December Daily) list Card library's cards with their label (photos.labelled_cards =
  CardLibrary.labelled_files, media.card_labels); `_from_note` (in Card library, or labelled) → read_meta gives the
  note's Meta, and a model.regroup wrapper (`_note_metas`) puts it over any read/kept picture Meta; `_read_done`
  syncs a shown label view. DayStrip.scrollbar_room: the strip is narrower by the scrollbar (it covered day 31).
  Card images aren't marked missing-data (MISSING_SKIP).
  The user's rule (NEVER break it): nothing in the notes' Images folder (the untouched cards) is ever overwritten,
  written, renamed, moved, recycled or tagged (new copies under free names are fine: Bug 52; a colour label is the
  one tag allowed, 0.7.149, the user's request): `protect.py` (folders = card_library's; install() wraps
  fileops recycle/move/copy/rename/move_one, ExifTool.write, main_window's convert_file/save_crop; save_edit and
  save_print check). Edit's Save on a card = `photos.copy_edits_to` (card_library) → a copy in the print folder
  ("<name> - edited"/" - journaled"; no print folder: not saved), photo_edit.save_edit(copy_to=).
- 0.7.153 (approved mock-ups): `under_photos.py` (UnderPhotos: ⚙ › Show under photos for the folder/view shown;
  media.under_photos[key] (key_of: "folder:<normcase>", "view:<id>", "cards:<id>"), media.under_usual (None = name +
  Photos' thumb_info); wraps photos.open_folder → apply; Photo Manager's View › Show under thumbnails hidden). Changed
  inside photo_manager's grid: INFO_FIELDS + location/label, ThumbDelegate.show_name / text_height.
  `bar_custom.py` (Customize top bar: BarSetup per part, shell `bar_setups`/`_custom_bars`; items by `name_of`
  (property "mm_name" for buttons whose words change: Music Layout, Photos Favourite, Movies View); media.top_bars[part]
  = "|", "~", {"id","style","text"}; `apply` (off-bar actions added to the window: shortcuts kept; Settings never off);
  CustomizeDialog (two _List drag lists, preview = bar.grab() — not from resizeEvent: that crashed Qt later; `done`
  disconnects the lists' signals); bars.SPARE = actions rearrange took off; ⚙ menu + right-click the bar).
- 0.7.154: Bug 57 `winshell.open_with` = SHOpenWithDialog (OAIF_ALLOW_REGISTRATION|OAIF_EXEC; rundll32 fallback;
  changed inside photo_manager). Bug 58: CardTools `_back_to_box` after font/spacing activated, size editingFinished
  or its arrows clicked (`_SizeWatch`). `new_prints.py` (NewPrints: print folder + one level, every 30 s + watcher;
  cache_dir()/print-seen.json per folder, the first look only notes; new pictures → Basket.add; sheets left out).
- 0.7.155 (the user: Trim IS LOUD): TrimWindow(volume=) = its own Volume slider (grid column 4), started by
  shell.trim_song at music.player.volume; `_volume` = player.py's cubic curve on the preview's QAudioOutput.
- 0.7.156 (approved mock-up): `story.py` = the Story tab (switch's third; shell.side page 3, `self.story`; SIDE_PAGES,
  `_kept_side`; hidden in Card library): `read_week` reads <vault>/Planning & Productivity/Journal Entries/<year>/<date>.md
  properties (own `properties`: `|-` text, wrapped quotes) for LayoutsPanel.album_week; Day.did (Places, Activities less
  LEFT_OUT, steps on the best day), words (Notes without time/emoji/"Feeling …"), media (Related without the year).
  The user's rules: it never drafts or writes anything; labels (Tag) flat, not like chips; the panel never gets wider
  (Tag elides, `fit`); no people shown with a place (the notes don't say who was where).
- 0.7.157 (approved mock-up): Match a week = the Filter panel's first card (`FilterPanel._week_card`/`show_week`/`_agree`) +
  `week_match.py` (no Qt: `themes` by the tables BY_DATE (the user: christmas December 15–26 only) / BY_DAY / KINDS /
  PLACE_TAGS, else the season; `shares`/`colours` = photo pixels → her colour names, tuned on her own cards' labels;
  `passes`: stamps by theme only, papers out unless Type asks). `CardLibrary.set_week`/`_look` (background): view
  "week", "week_found", "week_before" (chips, group, sort put back by No week). One source of truth = `chosen()`.
  Photos = the week's print copies without a label, else Camera Roll by Photos' meta cache. Sort MATCH "card:match".
- 0.7.158 (the user's request): Print sheet's sliders start at print_sheet.START_COLOUR (brightness 24, contrast 9,
  saturation 6) for every photo each time it opens; nothing remembered (settings print_brighter/print_colour/
  print_brighter_last and BRIGHTER are gone). Saved sheets start at 0 (their colour is in them).
- 0.7.159 (the user's request): Match a week's first look also sets Type = card_library.WEEK_TYPES present in the
  cards (unless Type was chosen already); week_before keeps Type too, so No week puts it back.
- 0.7.160 (the user's rule; changed inside photo_manager): KeywordPanel._add_typed no longer puts typed keywords in the
  set (a spelling from any set is used); `_chip_menu` (every Other keywords chip) has "Add … to this set". Phone 0.1.51:
  AppModel.remember gone (DetailsScreen's + Add writes to the photos only).
- 0.7.161 (the user's request): layouts.SPOT_WORDS ("photo", "clipping mas") / `spot_name` = a photo spot's layer
  name, used by psd_spots and template_layers.is_spot (VERSION 3, so cached cuts are made again).
- 0.7.162 (approved mock-up A): `card_picker.py` = Insert › From Card library (CardPicker: QListView IconMode on `_Cards`
  (thumbnails via Photos' thumbs cache, Background(2); drags as file URLs, which Edit/Fill already take) + the same
  card_library.FilterPanel on `_State` (a CardLibrary look-alike: chosen/set_chosen/week/set_week/look/refilter;
  media.card_picker = its own filters, week, sort). Opens on the photo's week (`day_of` = Photos' date taken).
  CardLibrary.week_work / take_found split out of _look (shared). `add_menu` = the ▾ on Edit's picture bar "Add picture"
  and Fill's ＋ Insert (From Card library…, From a file…, media.insert_recent via `remember`). Edit's Insert button
  stays the tool toggle: opening it with no pictures opens the picker (`choose_picture`; `choose_file` = the old dialog).
- Bug 59 (0.7.163; the user saw Fill's "Photos to choose from" empty, not reproduced here): FillMode.chosen_photos
  falls back to TemplatesPanel.selected (what the Fill button counted) when the grid's selection is empty.
  0.7.164 (still empty; the spots had the photos; not reproduced with a PSD of "clipping mask" spots either):
  FillView._thumb takes Photos' Item.thumb (FillView.photos_model, set by FillMode), else thumbs.thumbnail at
  THUMB_PIXELS with the grid's cache; _badges/start re-lay the strip (doItemsLayout); `_log` → cache_dir()/fill.log
  (each open: chosen, strip count, pictures ready, size, shown; each thumbnail failure). The user: fixed by 0.7.164.
- 0.7.165 (approved mock-up A + B's "Leaving out:" line, no count): a Filter chip cycles off → chosen → left out → off
  (FilterPanel._cycle; `_show_out`: OUT_STYLE red "✕ only …", out_rows = each chip card's foot line, its ✕ = _cycle).
  view["leave_out"] {key: values} (CardLibrary/_State leave_out/set_leave_out; Clear takes it too); `card_notes.left_out`
  = the card's pieces for the key all within the left-out chips' (christmas + winter stays). Chips answer `clicked`, not
  toggled. Copies of cards (protect.protected source) drop the label: "--XMP:Label" in save_print and save_edit (the
  user's choice: card labels sort the library). story.Tag.fit also caps its maximum width (the test saw one at 577 px).
- 0.7.166 (approved mock-up A, without its note): the label view dialog's "Hide these photos in Project Life" =
  view["hide_in_pl"] (default True). `PhotoViews.hides(label)` (photos.hides_label): hidden unless every label view
  with that label has it off (no view: hidden). Used by `_plain`'s hide_labelled and layouts_panel `labelled`/`hides`
  (selected_group, week prints, week cards).
- Bug 60 (0.7.167): **Status** fixed here (test). **Cause** copies of cards made before 0.7.165 kept the card's label
  (Explorer doesn't show labels), so Project Life hid them. **Fix** `CardLibrary.unlabel_old_copies` after each read:
  print folder (+ one level) files whose `album_copies.originals` stem is a card picture's, XMP:Label read on photos.bg,
  cleared with photos.write_metadata (never protect.protected paths). edit_mode's Print size no longer notes a card's
  label for its copy in the label index. **Test** test_old_card_copies_lose_the_card_s_label.
- 0.7.168 (the user's requests, approved mock-ups): PictureStep.shadow = (size, darkness) or None: `card_edit.shadow_mask`
  (the picture's alpha, blurred; offset by the card's shorter side) drawn by draw_picture (Edit) and
  template_paint.draw_pictures (Fill, cached `_shadow`); `card_tools.ShadowControls` in both; media.card_shadow = last used.
  `pop_out.py` = Folders list right-click › Pop out on every Photos entry (PopOuts on the shell; PopOut reuses
  card_picker's `_Cards`/`card_grid`; `list_entry` = what the entry shows). Only for looking: its drags carry
  folders.VIEW_ONLY (changed inside photo_manager), which dropped_files refuses, so nothing is ever moved by it.
  Note is always on the bar, enabled by CardLibrary._note_button; `note_of` finds a copy's card by name (_COPY_TAIL).
  tests/shell/conftest.py hides OneDrive: on the user's PC settings_sync/backup would write into the real one.
- 0.7.170 (the user's request, approved mock-up): Edit's Print size › Free (`edit_view._Inches` ×2, media.print_free);
  the size travels by name ("1.5x1.5") and `print_size.by_name` makes it (BY_NAME first). Names with decimals are read
  by album_copies._COPY, card_library._COPY_TAIL and day_plan._SIZE. Not in Fill a Photo Template's sizes.
  pytest: a test over 300 s stops the run with its traceback (pyproject).
- 0.7.169 (the user's request, approved mock-up): Edit's Photo ▾ = `card_picker.add_photo_menu`: From Media Manager ▸
  `PopOuts.entries()` → `PopOuts.open(key, name, pick)` (a PopOut whose click hands the photo to PhotoPanel; one at a
  time, apart from plain pop-outs, closed by EditMode.leave), From a file… = choose_photo.
- `card_edit.py` (no Qt but QTextDocument for text: FillStep/TextStep kept as fractions of the shown picture, replayed at
  preview and full size, px_per_pt = card DPI/72; Recolour = the area's mean shifted to the picked colour exactly) and
  `card_tools.py` (Edit's Text/Fill bars, TextBox, ColourRow, PhotoPanel; settings card_text/card_fill/card_recent;
  approved mock-ups). JPG/PNG only; `save_edit(steps=...)` saves a copy "<name> - journaled" (the blank card stays).
  Picture (0.7.59, key I): PictureStep(path, box) drawn by card_edit.draw_picture (open_picture keeps PNG alpha;
  place_picture/move_box/resize_box = proportions kept); CardTools' "picture" tool, CompareView takes Explorer drops;
  card_tools.draw_handles/handle_at shared with the Fill window.
  0.7.61 (user's request): moving a text or picture snaps to the card's middle (card_tools.SNAP px) with Edit's green
  centre lines (`draw_centre_lines`); text snaps by its words (`card_edit.snap_text`/`text_extent`), not its box.
  0.7.62: TextStep.spans = words bold/italic unlike the box ((start, end, b, i); card_edit spans_of/put_spans/
  rebase_spans/toggle_selection; B/I act on a selection, Edit's TextBox and Fill's TextPanel); Edit's Ctrl+C/Ctrl+V
  copies a whole box (card_tools.BOX_MIME, copy_box/paste_box); a press within GRAB px of the typing box holds its
  frame (begin_drag/drag_to); a click away only closes it (_closed_one). print_sheet_window._PRINTER: one QPrinter
  for the session (the driver's Preferences kept between prints; `kept_printer`, let go at aboutToQuit/atexit:
  Windows crashed otherwise). 0.7.63: saved sheets selected → `print_saved_sheets` (printed again as they are).
  Bug 39 (0.7.83): `printer_setup.py` saves the printer + its DEVMODE after the dialog's OK (`ask_printer`;
  Qt6PrintSupport's exported QWin32PrintEngine::globalDevMode/setGlobalDevMode via ctypes; settings.printer_name/
  printer_setup) and `kept_printer(name, media)` restores it. ☀ Brighter remembered: settings.print_brighter (path →
  amount) + print_brighter_last (a photo never set starts so). 0.7.64: profiles listed by the name inside them (`print_sheet.profile_name`; Canon's files are CNBC4xx0.ICC).
  0.7.70 (approved mock-up): `basket.py` = the Print sheet basket (media.print_basket; * on the grid = `toggle`,
  an event filter; `grid.draw_basket` via `paint_flags(basket=)`/delegate.in_basket; "Print (N)" = print_action's
  icon text; follows fileops.move (wrapped once, `_LISTENERS`) and model.rename_paths). open_print_sheet = basket +
  selection; `PrintSheetWindow._out_of_basket` after print/save takes out only the placed photos (the user's rule:
  left-over ones stay).
- `zoom.py`: mouse-wheel zoom/pan, used by the Edit window and patched into Photo Manager's preview CropCanvas.
- `android/`: the Android companion app (Kotlin; user's choice). `core/` is plain Kotlin and tested here
  (`gradle -p android :core:test`): Photo Manager's tag places (XMP dc:subject + IPTC keywords; PNG: XMP iTXt only, `Png.kt`; xmp:Label,
  xmp:Rating 5 = Star, xmpDM:good = Bookmark), templates/rename pattern, the edit maths (port of photo_edit.py),
  the ✨ mark as XMP photoshop:History. `app/` (Compose) is built by .github/workflows/android.yml (no Android
  SDK here); releases are `android-<android/version.txt>`. Sync: every change is done to the phone's photo and
  queued (SyncQueue) to be done to the same photo in OneDrive's Camera Roll (Microsoft Graph, device-code
  sign-in, the user's own Azure app ID). Browsing OneDrive (☁ in the folder menu): `CloudPhotos.kt` lists Camera Roll and its
  year/month folders, keeps lists, thumbnails and opened photos in the app's cache (works offline), changes the
  cached copy and queues the change by item id (`onedrive-items`); only Camera Roll is browsed/edited (the user's choice); each Camera Roll folder lists its subfolders' photos too (`CloudPhotos.everything`, phone 0.1.50, the user's rule); 📁 Move (selection bar + Edit,
  `MoveDialog.kt`, + New folder) only INTO Pictures › 2026 / 2027 and their folders (`CloudPhotos.MOVE_TO`; their folder
  names read when ▸ opened, `OneDrive.subfolders`; nothing in them listed or downloaded) = Change.Move, done by the sync (`OneDrive.move`); after a OneDrive delete/move, the phone's copies (by name, else by date taken / the date in the name;
  `PhotoStore.onPhone`, `AppModel.offerPhoneCopies`) are offered for the phone's Trash (TrashRequest.phoneOnly: no OneDrive change); Settings › Wi-Fi only (Sync: UNMETERED). ⧉ Compare (2–4 selected, `CompareScreen.kt`: sideways, `bestLayout`, one shared zoom,
  the bar acts on the active photo). Videos (phone: MediaStore Images + Video tables, `PhotoStore.TABLES`; OneDrive: video/
  mimes, streamed via `OneDrive.streamUrl`): ▶ length on tiles, `VideoScreen.kt` (VideoView, timeline, ±10 s, Rename/
  Move/Delete, swipe = `openItem` across photos and videos); tags/dates aren't written into videos on the phone. Look (user's approved redesign mock-up): album week headers (`core` AlbumWeek.kt = the PC's
  album_week), Phone/OneDrive switch, yellow dot = change waiting, label strip, line icons (`Icons.kt`; `Tool` = icon + long-press name; selection actions in the grid's top bar, user's choice), Tags panel
  keyword chips filled = all selected have it / outlined = some (tap: onto all, or off all), Settings: sync first, one row per photo. `media_manager/companion.py` writes OneDrive\Documents\Phone\Media Manager\companion.json.
  `media_manager/phone_steam.py`: the phone's Steam "Import now" (steam-request.json → the PC runs Photos' Steam import
  without its dialog, checked every minute by `MediaWindow.check_phone_steam` → steam-result.json).
  Keyword sets both ways: the phone's set changes (`PhoneSets.kt`, phone-keyword-sets.json) → `phone_sets.py` /
  `MediaWindow.check_phone_sets` (every minute) → Photos' keyword_sets; companion.json's "phone_applied" = done up to (Photos' settings.phone_sets_applied,
  kept WITH the keyword sets since 0.7.25: an older copy saved over them makes the change be done again).
- Each part keeps its own settings file, so the user's existing Photo/Music settings carry over.
  `backup.py`: every part's settings copied to OneDrive\Documents\Phone\Media Manager\PC settings at close, restored
  at start when the PC has none. Android: `PhoneBackup.kt` (phone-settings.json, written at sync, read once after sign-in).
  The APK must be signed with the same key every build (secrets ANDROID_KEYSTORE_BASE64/PASSWORD), else every update
  needs an uninstall (all phone settings lost).
- Tests: `python -m pytest` (`tests/photo`, `tests/music`, `tests/shell`); GUI tests run offscreen.
  ffmpeg in `vendor/ffmpeg` or on PATH, ExifTool in `vendor/exiftool`.
- Ruff covers everything except the copied `photo_manager` (and its tests).
- Release: bump `media_manager/__init__.py` and `pyproject.toml`, add a CHANGELOG entry, push to main;
  CI builds, self-tests the exe and publishes the release.

The user's requirements (keep them):
- Everything must work with Plex, Plexamp and Symfonium. Show mock-ups before visual changes;
  never make visual changes that weren't asked for.
- Music: flat library in OneDrive; lyrics embedded AND `<song>.txt`; no cover.jpg; ratings in files; MP3 V0;
  never re-encode MP3s.
- Keep it simple and reliable.
- Never name Affinity (or another editing program) in the app: say "External Editor" (0.7.87).
- Once the user approves building something, release it when it's built and tested: don't ask again
  (PC version bump; also android/version.txt when the phone changed).
