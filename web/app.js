"use strict";
const $ = (id) => document.getElementById(id),
  el = (type, text = "", cls = "") => {
    const node = document.createElement(type);
    node.className = cls;
    node.textContent = text;
    return node;
  };
const local = location.protocol === "file:",
  entry = $("entry"),
  examples = $("examples"),
  head = $("head"),
  version = $("version");
const encoder = $("encoder"),
  titles = {
    brut: "Sans filtrage",
    viterbi: "Filtrage statistique · Viterbi",
    contexte: "Filtrage contextuel",
    morphologie: "AlKhalil avec contrôle du contexte",
    hybride: "Filtrage hybride · résultat final",
  };
const names = {
  ADJ: "Adjectif",
  ADP: "Adposition",
  ADV: "Adverbe",
  AUX: "Auxiliaire",
  CCONJ: "Conjonction de coordination",
  DET: "Déterminant",
  INTJ: "Interjection",
  NOUN: "Nom commun",
  NUM: "Numéral",
  PART: "Particule",
  PRON: "Pronom",
  PROPN: "Nom propre",
  PUNCT: "Ponctuation",
  SCONJ: "Conjonction de subordination",
  SYM: "Symbole",
  VERB: "Verbe",
  X: "Autre ou indéterminé",
};
function color(node, t) {
  const ink =
    {
      VERB: "#087464",
      AUX: "#087464",
      NOUN: "#2358bc",
      PROPN: "#7342bf",
      PRON: "#994482",
      ADJ: "#96490c",
      DET: "#4e57ac",
      ADP: "#106882",
      ADV: "#84490d",
      X: "#b33142",
    }[t] || "#475771";
  node.style.cssText =
    "--ink:" + ink + ";--bg:" + ink + "0e;--edge:" + ink + "32";
  node.title = names[t] || t;
  return node;
}
let current = null,
  pageIndex = 0,
  layout = "cards",
  previous = null;
const labels = {
  viterbi: "Transitions, lexique et règles de Viterbi",
  contexte: "Contexte, lexiques et confiance du classifieur",
  verbe_pronom: "Verbe avec pronom suffixé",
  possessif_parenté: "Possessif sur un nom de parenté",
  adjectif_brut: "Lecture adjectivale rétablie",
  verbe_seul: "Lecture verbale confirmée",
  nom_defini: "Nom défini confirmé par AlKhalil",
  nom_propre_contexte: "Nom propre suggéré par le contexte",
  interrogatif: "Adverbe en début de question",
  relatif: "Pronom relatif après un antécédent",
  possession: "Nom et pronom possessif",
  objet: "Verbe et pronom objet",
};

// Chaque étape peut scinder un segment. Conserver les positions d’origine.
function align(stages) {
  const rows = stages.brut.map(([word, tag], i) => ({
    word,
    tag,
    i,
    parts: {},
  }));
  for (const key of Object.keys(titles)) {
    let cursor = 0;
    for (const row of rows) {
      let text = "",
        parts = [];
      while (text.length < row.word.length && cursor < stages[key].length) {
        const part = stages[key][cursor++];
        parts.push(part);
        text += part[0];
      }
      if (text !== row.word) throw Error("Alignement impossible");
      row.parts[key] = parts;
    }
    if (cursor !== stages[key].length) throw Error("Alignement incomplet");
  }
  let n = 1;
  for (const [i, row] of rows.entries()) {
    row.sentence = n;
    const parts = row.parts[version.value];
    row.changed = parts.length !== 1 || parts[0][1] !== row.tag;
    const end = /^[.؟!?…]+$/u;
    if (
      end.test(row.word) &&
      !end.test(rows[i + 1]?.word || "") &&
      !(
        row.word === "." &&
        /\d$/.test(rows[i - 1]?.word) &&
        /^\d/.test(rows[i + 1]?.word)
      )
    )
      n++;
  }
  return rows;
}
// Répartir les segments par phrase et par page, sans perdre leurs indices.
function paginate(rows, long, only) {
  if (!long) return [rows];
  const pages = [];
  for (const row of rows) {
    let last = pages.at(-1);
    if (
      !last ||
      last.length >= 20 ||
      (!only && last[0].sentence !== row.sentence)
    ) {
      last = [];
      pages.push(last);
    }
    last.push(row);
  }
  return pages.length ? pages : [[]];
}
function strip(parts) {
  const box = el("div", "", "strip");
  box.dir = "rtl";
  for (const [w, t] of parts) {
    const node = color(el("span", w + " "), t);
    node.append(el("b", t));
    box.append(node);
  }
  return box;
}
function badge(tag) {
  return color(el("span", tag, "badge"), tag);
}
function tableRows(rows) {
  $("compareBody").replaceChildren();
  for (const r of rows) {
    const tr = el("tr"),
      word = el("td", r.word),
      before = el("td"),
      after = el("td");
    word.dir = "rtl";
    word.lang = "ar";
    const open = el("button",r.word,"openWord");
    open.onclick = () => inspectWord(r);
    word.replaceChildren(open);
    before.append(badge(r.tag));
    const parts = r.parts[version.value];
    for (const [w, t] of parts) {
      const line = el("div", "", "pair");
      if (parts.length > 1) line.append(el("bdi", w));
      line.append(badge(t));
      after.append(line);
    }
    if (r.changed) tr.className = "modified";
    tr.append(
      el("td", String(r.i + 1)),
      word,
      before,
      after,
      el(
        "td",
        parts.length > 1 ? "Scindé" : r.changed ? "Modifié" : "Identique",
      ),
    );
    $("compareBody").append(tr);
  }
}
// Recalculer la vue à partir des résultats déjà reçus, sans réexécuter le modèle.
function draw() {
  $("exportInfo").textContent = "";
  if (!current) return;
  const stages = current.models[head.value],
    tags = stages[version.value],
    raw = version.value === "brut";
  const all = align(stages),
    long = Math.max(all.length, tags.length) > 25;
  if (previous !== current) {
    previous = current;
    pageIndex = 0;
    layout = "cards";
    $("only").checked = false;
    $("showRaw").checked = !long;
    $("history").open = !long;
    $("details").open = false;
  }
  if (raw) $("only").checked = false;
  const only = $("only").checked,
    changes = all.filter((r) => r.changed);
  const pages = paginate(only ? changes : all, long, only);
  pageIndex = Math.min(Math.max(pageIndex, 0), pages.length - 1);
  const rows = pages[pageIndex],
    cards = layout === "cards";
  const visible = (k) => rows.flatMap((r) => r.parts[k]);
  $("output").classList.toggle("compact", long);
  $("caption").textContent =
    encoder.value +
    "  /  " +
    head.value +
    "  ·  " +
    titles[version.value] +
    "  ·  " +
    tags.length +
    " segments";
  $("stats").hidden = !long;
  const count =
    current.text.match(/[\p{L}\p{N}][\p{L}\p{M}\p{N}]*/gu)?.length || 0;
  $("stats").replaceChildren();
  for (const [label, n] of [
    ["Mots", count],
    ["Phrases détectées", all.at(-1)?.sentence || 0],
    ["Segments", tags.length],
    ["Segments modifiés", changes.length],
  ]) {
    const stat = el("div");
    stat.append(el("b", String(n)), label);
    $("stats").append(stat);
  }
  $("cards").setAttribute("aria-pressed", cards);
  $("table").setAttribute("aria-pressed", !cards);
  $("rawLabel").hidden = !cards || raw;
  $("onlyLabel").hidden = raw;
  $("nchange").textContent = " (" + changes.length + ")";
  $("pager").hidden = !long || !rows.length || pages.length < 2;
  $("prev").disabled = pageIndex === 0;
  $("next").disabled = pageIndex === pages.length - 1;
  $("position").textContent =
    (only
      ? "Modifications du texte"
      : "Phrase " +
        rows[0]?.sentence +
        " · segments bruts " +
        (rows[0]?.i + 1) +
        "–" +
        (rows.at(-1)?.i + 1)) +
    "   /   Page " +
    (pageIndex + 1) +
    " sur " +
    pages.length;
  $("empty").hidden = !!rows.length;
  $("raw").hidden = $("rawTitle").hidden =
    raw || !cards || !$("showRaw").checked || !rows.length;
  $("raw").replaceChildren(strip(visible("brut")));
  $("tokens").hidden = $("title").hidden = !cards || !rows.length;
  $("compare").hidden = cards || !rows.length;
  $("afterLabel").textContent = raw ? "Résultat" : "Après filtrage";
  $("title").textContent = titles[version.value];
  $("tokens").replaceChildren();
  $("legend").replaceChildren();
  $("steps").replaceChildren();
  for (const row of rows) {
    for (const [w, t] of row.parts[version.value]) {
      const node = color(
        el("button", "", "token" + (row.changed ? " changed" : "")),
        t,
      );
      node.append(el("b", w), el("span", t));
      node.title +=
        " · Segment " +
        (row.i + 1) +
        (row.changed ? " · Avant : " + row.tag : "");
      node.onclick = () => inspectWord(row);
      $("tokens").append(node);
    }
  }
  tableRows(rows);
  for (const t of new Set(visible(version.value).map((pair) => pair[1])))
    $("legend").append(color(el("span", t + " · " + names[t]), t));
  if (cards && rows.some((r) => r.changed))
    $("legend").prepend(el("span", "Trait bleu · modification", "keychange"));
  $("details").hidden = !rows.length;
  for (const [k, label] of Object.entries(titles)) {
    const row = el("div", label);
    row.append(strip(visible(k)));
    $("steps").append(row);
  }
  $("why").replaceChildren();
  $("history").hidden = raw;
  const notes = stages.notes.filter(
    (x) => version.value !== "viterbi" || x[3] === "viterbi",
  );
  $("notesTitle").textContent =
    (long ? "Décisions du filtre sur tout le texte" : "Décisions du filtre") +
    " (" +
    notes.length +
    ")";
  // Les positions se rapportent aux segments initiaux, même après une scission.
  const groups = new Map();
  for (const note of notes) {
    const key = JSON.stringify(note);
    groups.set(key, (groups.get(key) || 0) + 1);
  }
  for (const [key, count] of groups) {
    const [word, before, target, rule] = JSON.parse(key);
    const [from, to] = rule === "viterbi" ? ["brut","viterbi"] :
      rule === "contexte" ? ["viterbi","contexte"] :
      ["relatif","possession","objet"].includes(rule) ? ["morphologie","hybride"] :
      ["contexte","morphologie"];
    const after = target.startsWith(word + "/") ? target.slice(word.length + 1) : target;
    const positions = all.filter(r => {
      const src = r.parts[from], dest = r.parts[to];
      return src.some(([w,t]) => w === word && t === before) &&
        (dest.map(pair => pair.join("/")).join(" ") === target ||
         dest.some(([w,t]) => w === word && t === after));
    }).map(r => r.i + 1);
    const line = el("p"), label = el("b");
    label.append(el("bdi",word), "  ·  ", before, " → ", el("bdi",after));
    line.append(label, el("span",labels[rule] || rule));
    if (count > 1) line.append(el("span","× " + count,"freq"));
    if (positions.length === count)
      line.append(el("span","N° " + positions.join(", "),"locations"));
    $("why").append(line);
  }
  if (!notes.length) $("why").append(el("p", "Aucune intervention."));
  $("output").hidden = false;
}
$("cards").onclick = () => {
  layout = "cards";
  draw();
};
$("table").onclick = () => {
  layout = "table";
  draw();
};
$("only").onchange = () => {
  pageIndex = 0;
  draw();
};
$("showRaw").onchange = draw;
$("prev").onclick = () => {
  pageIndex--;
  draw();
};
$("next").onclick = () => {
  pageIndex++;
  draw();
};
function reset() {
  current = null;
  $("output").hidden = true;
  $("msg").textContent = "";
}
function countInput() {
  const n = entry.value.length;
  $("count").textContent = n + " / 600 caractères";
  $("count").classList.toggle("over", n > 600);
}
// Envoyer uniquement le texte et le choix de l’encodeur. Le serveur renvoie les deux têtes.
async function run() {
  countInput();
  if (entry.value.length > 600) {
    reset();
    $("msg").textContent = "Texte trop long. Divisez-le en passages de 600 caractères maximum.";
    return;
  }
  reset();
  const text = entry.value.trim();
  if (!text) {
    $("msg").textContent = "Saisissez une phrase arabe.";
    return;
  }
  if (local) {
    $("msg").textContent = "Ouvrez LANCER.cmd pour activer le moteur.";
    return;
  }
  encoder.disabled =
    $("go").disabled =
    examples.disabled =
    entry.readOnly =
    $("clear").disabled =
      true;
  $("go").textContent = "Analyse…";
  $("msg").textContent =
    "Chargement et analyse en cours… Le premier accès à un encodeur peut prendre plusieurs minutes.";
  try {
    const r = await fetch("/analyser", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, encoder: encoder.value }),
    });
    const data = await r.json();
    if (!r.ok) throw Error(data.error || "Relancez LANCER.cmd.");
    current = data;
    $("msg").textContent = "";
    draw();
  } catch (e) {
    $("msg").textContent =
      e instanceof TypeError
        ? "Serveur indisponible. Relancez LANCER.cmd."
        : e.message;
  } finally {
    $("go").textContent = "Analyser  →";
    encoder.disabled =
      $("go").disabled =
      examples.disabled =
      entry.readOnly =
      $("clear").disabled =
        false;
  }
}
$("mode").textContent = local ? "Aperçu · lancer le serveur" : "Moteur local";
examples.add(new Option("Exemples…", ""));
for (const text of [
  "كتب محمد الدرس.",
  "هذه كتب مفيدة.",
  "كيف نحمي الأطفال من التلوث؟",
  "يعمل أبي مهندسا في شركة كبيرة.",
  "أهنئكم على هذا النجاح.",
])
  examples.add(new Option(text, text));
entry.value = examples.options[1].value;
encoder.onchange = () => {
  reset();
  if (entry.value.trim()) run();
};
examples.onchange = () => {
  if (examples.value) {
    entry.value = examples.value;
    run();
  }
};
entry.oninput = () => {
  countInput();
  reset();
  examples.value = "";
};
entry.onkeydown = (e) => {
  if (e.ctrlKey && e.key === "Enter" && !entry.readOnly) {
    e.preventDefault();
    run();
  }
};
$("go").onclick = run;
$("clear").onclick = () => {
  entry.value = "";
  entry.oninput();
  entry.focus();
};
head.onchange = version.onchange = () => {
  pageIndex = 0;
  draw();
};
// Exports autonomes. Utiliser le résultat complet, indépendamment de la pagination.
function reportData() {
  const stages = current.models[head.value],
    mode = version.value,
    rows = align(stages);
  const data = rows.map((row) => {
    const parts = row.parts[mode];
    return [
      row.i + 1,
      row.sentence,
      row.word,
      row.tag,
      parts.map((x) => x[0]).join("\n"),
      parts.map((x) => x[1]).join("\n"),
      parts.map((x) => names[x[1]]).join("\n"),
      parts.length > 1 ? "Scindé" : row.changed ? "Modifié" : "Identique",
    ];
  });
  return {
    stages,
    mode,
    data,
    text: current.text,
    model: encoder.value + " · " + head.value,
    info:
      titles[mode] +
      "    /    " +
      stages[mode].length +
      " segments    /    " +
      rows.filter((x) => x.changed).length +
      " modifications",
    filename: ["ArabPOS", encoder.value, head.value, mode].join("_"),
  };
}
const utf8 = (s) => new TextEncoder().encode(s);

// Conteneur ZIP sans compression pour les petits documents Office Open XML.
// Assembler les fichiers du classeur dans une archive ZIP créée côté navigateur.
function pack(files) {
  const local = [],
    central = [];
  let size = 0,
    dirsize = 0;
  function header(length, fields) {
    const bytes = new Uint8Array(length),
      dv = new DataView(bytes.buffer);
    for (const [i, v, width] of fields)
      width === 4 ? dv.setUint32(i, v, true) : dv.setUint16(i, v, true);
    return bytes;
  }
  for (const [path, content] of Object.entries(files)) {
    const name = utf8(path),
      data = utf8(content);
    let crc = -1;
    for (const b of data) {
      crc ^= b;
      for (let j = 0; j < 8; j++)
        crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
    }
    const common = [
      [4, 20],
      [12, 33],
      [14, ~crc, 4],
      [18, data.length, 4],
      [22, data.length, 4],
      [26, name.length],
    ];
    local.push(header(30, [[0, 0x04034b50, 4], ...common]), name, data);
    central.push(
      header(46, [
        [0, 0x02014b50, 4],
        [4, 20],
        ...common.map(([i, v, w]) => [i + 2, v, w]),
        [42, size, 4],
      ]),
      name,
    );
    size += 30 + name.length + data.length;
    dirsize += 46 + name.length;
  }
  const n = Object.keys(files).length;
  return new Blob(
    [
      ...local,
      ...central,
      header(22, [
        [0, 0x06054b50, 4],
        [8, n],
        [10, n],
        [12, dirsize, 4],
        [16, size, 4],
      ]),
    ],
    {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    },
  );
}
function workbook(report) {
  const ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
  const xml = (x) =>
    String(x)
      .replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g, "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");
  const relationships = (items) =>
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
    items
      .map(
        ([type, target], i) =>
          '<Relationship Id="rId' +
          (i + 1) +
          '" Type="' +
          rel +
          "/" +
          type +
          '" Target="' +
          target +
          '"/>',
      )
      .join("") +
    "</Relationships>";
  const files = {};
  const type = (path, kind) =>
    '<Override PartName="/xl/' +
    path +
    '.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.' +
    kind +
    '+xml"/>';
  files["[Content_Types].xml"] =
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>' +
    type("workbook", "sheet.main") +
    type("styles", "styles") +
    type("worksheets/sheet1", "worksheet") +
    type("worksheets/sheet2", "worksheet") +
    "</Types>";
  files["_rels/.rels"] = relationships([["officeDocument", "xl/workbook.xml"]]);
  files["xl/workbook.xml"] =
    '<workbook xmlns="' +
    ns +
    '" xmlns:r="' +
    rel +
    '"><sheets><sheet name="Analyse" sheetId="1" r:id="rId1"/><sheet name="Étapes" sheetId="2" r:id="rId2"/></sheets></workbook>';
  files["xl/_rels/workbook.xml.rels"] = relationships([
    ["worksheet", "worksheets/sheet1.xml"],
    ["worksheet", "worksheets/sheet2.xml"],
    ["styles", "styles.xml"],
  ]);
  const fonts = ["243451", "FFFFFF", "FFFFFF", "2844B8", "192D52"]
    .map(
      (c, i) =>
        "<font>" +
        (i && i !== 4 ? "<b/>" : "") +
        '<sz val="' +
        [11, 16, 11, 11, 14][i] +
        '"/><color rgb="FF' +
        c +
        '"/><name val="Arial"/></font>',
    )
    .join("");
  const fills = ["14284A", "3654C4", "EFF3FF", "E0F6EF", "F5F8FC"]
    .map(
      (c) =>
        '<fill><patternFill patternType="solid"><fgColor rgb="FF' +
        c +
        '"/><bgColor indexed="64"/></patternFill></fill>',
    )
    .join("");
  const styles = [
    [0, 0],
    [1, 2],
    [3, 4],
    [4, 6],
    [2, 3],
    [0, 6],
    [3, 5],
    [4, 0],
    [4, 5],
    [4, 6],
  ]
    .map(
      ([f, b], i) =>
        '<xf numFmtId="0" fontId="' +
        f +
        '" fillId="' +
        b +
        '" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center" wrapText="1" ' +
        (f === 4
          ? 'readingOrder="2" horizontal="right" indent="1"'
          : i === 1 || i === 2
            ? 'horizontal="left" indent="1"'
            : 'horizontal="center"') +
        "/></xf>",
    )
    .join("");
  files["xl/styles.xml"] =
    '<styleSheet xmlns="' +
    ns +
    '"><fonts count="5">' +
    fonts +
    '</fonts><fills count="7"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>' +
    fills +
    '</fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="10">' +
    styles +
    '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>';
  function sheet(headers, values, widths, arabic, main) {
    const end = String.fromCharCode(64 + headers.length);
    function row(i, items, h, sty) {
      const cells = items.map((v, j) => {
        const attr =
          ' r="' + String.fromCharCode(65 + j) + i + '" s="' + sty(j) + '"';
        return typeof v === "number"
          ? "<c" + attr + "><v>" + v + "</v></c>"
          : "<c" +
              attr +
              ' t="inlineStr"><is><t xml:space="preserve">' +
              xml(v) +
              "</t></is></c>";
      });
      return (
        '<row r="' +
        i +
        '" ht="' +
        h +
        '" customHeight="1">' +
        cells.join("") +
        "</row>"
      );
    }
    const cols = widths
      .map(
        (w, i) =>
          '<col min="' +
          (i + 1) +
          '" max="' +
          (i + 1) +
          '" width="' +
          w +
          '" customWidth="1"/>',
      )
      .join("");
    let body =
      row(1, ["ArabPOS    /    " + report.model], 34, () => 1) +
      row(
        2,
        [main ? report.info : "Toutes les étapes du traitement"],
        26,
        () => 2,
      ) +
      row(
        3,
        [report.text],
        Math.min(
          400,
          16 +
            23 *
              report.text
                .split("\n")
                .reduce((a, x) => a + Math.max(1, Math.ceil(x.length / 80)), 0),
        ),
        () => 3,
      ) +
      row(4, headers, 27, () => 4);
    values.forEach((items, i) => {
      const changed = main && items[7] !== "Identique";
      const lines = Math.max(
        ...arabic.map((j) =>
          items[j]
            .split("\n")
            .reduce((a, x) => a + Math.max(1, Math.ceil(x.length / 15)), 0),
        ),
      );
      body += row(i + 5, items, Math.min(400, 8 + 21 * lines), (j) =>
        arabic.includes(j)
          ? changed
            ? 8
            : i % 2
              ? 9
              : 7
          : changed
            ? 6
            : i % 2
              ? 5
              : 0,
      );
    });
    return (
      '<worksheet xmlns="' +
      ns +
      '"><sheetViews><sheetView workbookViewId="0" showGridLines="0"><pane ySplit="4" topLeftCell="A5" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>' +
      cols +
      "</cols><sheetData>" +
      body +
      '</sheetData><autoFilter ref="A4:' +
      end +
      (4 + values.length) +
      '"/><mergeCells count="3">' +
      [1, 2, 3]
        .map((i) => '<mergeCell ref="A' + i + ":" + end + i + '"/>')
        .join("") +
      "</mergeCells></worksheet>"
    );
  }
  files["xl/worksheets/sheet1.xml"] = sheet(
    [
      "N°",
      "Phrase",
      "Segment initial",
      "Brut",
      "Segment obtenu",
      "UPOS",
      "Catégorie",
      "État",
    ],
    report.data,
    [8, 10, 25, 13, 25, 13, 34, 15],
    [2, 4],
    true,
  );
  const stages = [];
  for (const [k, label] of Object.entries(titles))
    report.stages[k].forEach(([w, t], i) =>
      stages.push([label, i + 1, w, t, names[t]]),
    );
  files["xl/worksheets/sheet2.xml"] = sheet(
    ["Étape", "N°", "Segment", "UPOS", "Catégorie"],
    stages,
    [45, 10, 30, 16, 40],
    [2],
    false,
  );
  return pack(files);
}

// Rendu A4 via le moteur de texte du navigateur pour conserver la liaison des lettres arabes.
async function pdfReport(report) {
  const canvas = el("canvas"),
    W = 794,
    H = 1123,
    scale = 2;
  canvas.width = W * scale;
  canvas.height = H * scale;
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  const ink = "#172b4e",
    blue = "#304fc1",
    muted = "#526380";
  function box(x, y, w, h, c) {
    ctx.fillStyle = c;
    ctx.fillRect(x, y, w, h);
  }
  function text(t, x, y, size, c = ink, bold = false, rtl = false, max = 700) {
    ctx.font = (bold ? "bold " : "") + size + "px Arial, sans-serif";
    ctx.direction = rtl ? "rtl" : "ltr";
    ctx.textAlign = rtl ? "right" : "left";
    ctx.fillStyle = c;
    ctx.fillText(String(t), x, y, max);
  }
  function wrap(t, width, size) {
    ctx.font = size + "px Arial, sans-serif";
    const lines = [];
    for (const paragraph of t.split(/\r?\n/)) {
      let line = "";
      for (const w of paragraph.split(/\s+/).filter(Boolean)) {
        const next = line ? line + " " + w : w;
        if (line && ctx.measureText(next).width > width) {
          lines.push(line);
          line = "";
        }
        if (ctx.measureText(w).width > width) {
          for (const ch of w) {
            if (ctx.measureText(line + ch).width > width) {
              lines.push(line);
              line = "";
            }
            line += ch;
          }
        } else line = line ? line + " " + w : w;
      }
      if (line) lines.push(line);
    }
    return lines;
  }
  const intro = wrap(report.text, 688, 18);
  const pages = [];
  let group = [],
    y = 139 + intro.length * 25 + 52;
  function pushPage() {
    pages.push(group);
    group = [];
    y = 164;
  }
  for (const [
    index,
    sentence,
    word,
    raw,
    result,
    tag,
    category,
    state,
  ] of report.data) {
    const before = wrap(word, 144, 17),
      after = wrap(result, 144, 17),
      tags = tag.split("\n");
    const h = 12 + Math.max(before.length, after.length, tags.length) * 22;
    if (y + h > 1050) pushPage();
    group.push({ index, before, after, raw, tags, state, h });
    y += h;
  }
  if (group.length) pushPage();
  const blobs = [];
  for (const [p, rows] of pages.entries()) {
    box(0, 0, W, H, "white");
    box(39, 37, 6, 48, blue);
    text("ArabPOS", 58, 60, 25, ink, true);
    text(report.model, 58, 84, 14, muted);
    text("ANALYSE MORPHOSYNTAXIQUE", 499, 57, 13, blue, true);
    text(report.info, 39, 112, 14, muted);
    let top = 132;
    if (!p) {
      box(39, top, 716, intro.length * 25 + 16, "#f1f5fc");
      intro.forEach((line, i) =>
        text(line, 741, top + 24 + i * 25, 18, ink, false, true, 688),
      );
      top += intro.length * 25 + 27;
    }
    box(39, top, 716, 32, ink);
    const xs = [50, 100, 270, 367, 538, 647];
    ["N°", "Segment initial", "Brut", "Segment obtenu", "UPOS", "État"].forEach(
      (label, i) => text(label, xs[i], top + 21, 13, "white", true),
    );
    top += 32;
    for (const r of rows) {
      const changed = r.state !== "Identique";
      box(
        39,
        top,
        716,
        r.h,
        changed ? "#e8f7f1" : r.index % 2 ? "#f6f8fc" : "white",
      );
      if (changed) box(39, top, 3, r.h, "#008665");
      const base = top + 23;
      text(r.index, 50, base, 13, muted);
      r.before.forEach((line, i) =>
        text(line, 248, base + i * 22, 17, ink, false, true, 144),
      );
      text(r.raw, 270, base, 13, muted, true);
      r.after.forEach((line, i) =>
        text(line, 515, base + i * 22, 17, ink, false, true, 144),
      );
      r.tags.forEach((t, i) => text(t, 538, base + i * 22, 13, blue, true));
      text(r.state, 647, base, 13, changed ? "#00694e" : muted, changed);
      top += r.h;
    }
    box(39, 1068, 716, 1, "#dbe2f2");
    text("ArabPOS    /    17 catégories UPOS", 39, 1093, 12, muted);
    text("Page " + (p + 1) + " / " + pages.length, 659, 1093, 12, muted);
    blobs.push(
      await new Promise((resolve, reject) =>
        canvas.toBlob(
          (b) => (b ? resolve(b) : reject(Error("PDF"))),
          "image/jpeg",
          0.94,
        ),
      ),
    );
  }
  const chunks = [],
    offsets = [0];
  let pos = 0;
  function write(x) {
    const b = typeof x === "string" ? utf8(x) : x;
    chunks.push(b);
    pos += b.size ?? b.length;
  }
  function obj(i, body, binary) {
    offsets[i] = pos;
    write(i + " 0 obj\n" + body);
    if (binary) {
      write("\nstream\n");
      write(binary);
      write("\nendstream");
    }
    write("\nendobj\n");
  }
  write("%PDF-1.4\n%âãÏÓ\n");
  obj(1, "<< /Type /Catalog /Pages 2 0 R >>");
  obj(
    2,
    "<< /Type /Pages /Count " +
      blobs.length +
      " /Kids [" +
      blobs.map((_, i) => 3 + i * 3 + " 0 R").join(" ") +
      "] >>",
  );
  blobs.forEach((img, i) => {
    const n = 3 + i * 3,
      cmd = utf8("q 595 0 0 842 0 0 cm /PageImage Do Q");
    obj(
      n,
      "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /XObject << /PageImage " +
        (n + 1) +
        " 0 R >> >> /Contents " +
        (n + 2) +
        " 0 R >>",
    );
    obj(
      n + 1,
      "<< /Type /XObject /Subtype /Image /Width " +
        canvas.width +
        " /Height " +
        canvas.height +
        " /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length " +
        img.size +
        " >>",
      img,
    );
    obj(n + 2, "<< /Length " + cmd.length + " >>", cmd);
  });
  const start = pos;
  write("xref\n0 " + offsets.length + "\n0000000000 65535 f \n");
  for (const o of offsets.slice(1))
    write(String(o).padStart(10, "0") + " 00000 n \n");
  write(
    "trailer\n<< /Size " +
      offsets.length +
      " /Root 1 0 R >>\nstartxref\n" +
      start +
      "\n%%EOF\n",
  );
  return new Blob(chunks, { type: "application/pdf" });
}
for (const format of ["xlsx", "pdf"]) {
  $(format).onclick = async () => {
    if (!current) return;
    const target = $("exportInfo");
    $(format).disabled = true;
    try {
      const report = reportData();
      target.textContent = "Préparation du fichier…";
      const blob =
        format === "xlsx" ? workbook(report) : await pdfReport(report);
      const a = el("a");
      a.href = URL.createObjectURL(blob);
      a.download = report.filename + "." + format;
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
      target.textContent =
        "Export complet · " + a.download + " · Toutes les pages incluses.";
    } catch (error) {
      console.error(error);
      target.textContent =
        "Échec de l’export. Relancez l’analyse puis réessayez.";
    } finally {
      $(format).disabled = false;
    }
  };
}
// Changer de vue sans effacer la dernière analyse de l’utilisateur.
function navigate(id) {
  for (const [tab, section] of Object.entries({intro:"start",home:"analyse",eval:"bench",help:"guide"})) {
    $(section).hidden = section !== id;
    $(tab).classList.toggle("active",section === id);
    if(section === id) $(tab).setAttribute("aria-current","page");
    else $(tab).removeAttribute("aria-current");
  }
  window.scrollTo(0,0);
}
$("intro").onclick = () => navigate("start");
$("home").onclick = $("startBtn").onclick = () => navigate("analyse");
$("help").onclick = $("learn").onclick = () => navigate("guide");
$("eval").onclick = $("explore").onclick = () => navigate("bench");
for(const btn of document.querySelectorAll("[data-test]")) btn.onclick = () => {
  navigate("analyse");
  if (entry.readOnly) return;
  examples.selectedIndex = Number(btn.dataset.test);
  examples.onchange();
};

// Calculer le meilleur score du corpus sélectionné à partir des mesures enregistrées.
function bench() {
  const key = $("corpus").value;
  $("bars").replaceChildren();
  $("rows").replaceChildren();
  const fmt = (x) => Number(x).toFixed(2).replace(".", ",") + " %";
  $("description").textContent = {
    test: "680 phrases du jeu de test PADT. Le modèle a été entraîné sur la partie train de ce corpus.",
    pud: "1 000 phrases d’un autre corpus, non utilisé pour l’entraînement. Ce test mesure la généralisation.",
    hors_train: "664 phrases du test PADT après exclusion des 16 phrases également présentes dans l’entraînement.",
    nouvelle40: "40 phrases utilisées pendant la mise au point du filtre. Ce diagnostic interne ne mesure pas la généralisation."
  }[key];
  const methods = ["Sans filtre","Viterbi","Hybride"];
  const top = scores.filter(r => r[0] === key).flatMap(r =>
    methods.map((m,i) => ({name:r[1]+" · "+r[2]+" · "+m, score:Number(r[i+4]), exact:r[i+7]+" / "+r[3]}))
  ).sort((a,b) => b.score-a.score)[0];
  $("best").replaceChildren(el("div","Meilleur micro-F1"),el("b",fmt(top.score)),
    el("div",top.name),el("div",top.exact+" phrases exactes"));
  for (const [id, enc, h, n, b, v, f, eb, ev, ef] of scores) {
    if (id !== key) continue;
    const name = enc + " · " + h,
      box = el("div");
    box.append(el("b", name));
    for (const [title, value] of [
      ["Brut", b],
      ["Viterbi", v],
      ["Hybride", f],
    ]) {
      const bar = el("div", "", "bar"),
        track = el("div", "", "track"),
        fill = el("div", "", "fill");
      fill.style.width = value + "%";
      track.append(fill);
      bar.append(title, track, fmt(value));
      box.append(bar);
    }
    $("bars").append(box);
    const row = el("tr");
    row.append(el("td",name));
    for (const x of [b,v,f]) row.append(el("td",fmt(x), +x === top.score ? "topScore" : ""));
    row.append(el("td",(+f > +b ? "+" : "") + (f-b).toFixed(2).replace(".",",") + " pts", +f >= +b ? "gain" : "loss"),
      el("td",ef + " / " + n));
    $("rows").append(row);
  }
  $("note").textContent =
    key === "pud"
      ? "Le filtre hybride améliore le micro-F1 sur le corpus externe PUD."
      : key === "nouvelle40"
        ? "Diagnostic interne utilisé pour concevoir les règles. Ce résultat est exploratoire."
        : "Sur PADT, Viterbi obtient le meilleur F1 des trois méthodes. Les conventions d’annotation des relatifs diffèrent de PUD.";
}
$("corpus").onchange = bench;
bench();
// Un seul dictionnaire alimente le guide et la fiche de chaque segment.
const lexicon = {
 ADJ:["صفة","جميل"], ADP:["حرف جر","في"], ADV:["ظرف","هنا"], AUX:["فعل مساعد","كان"],
 CCONJ:["حرف عطف","و"], DET:["محدّد","هذه"], INTJ:["اسم فعل أو تعجّب","آه"],
 NOUN:["اسم عام","كتاب"], NUM:["عدد","ثلاثة"], PART:["أداة","لم"], PRON:["ضمير","هو"],
 PROPN:["اسم علم","محمد"], PUNCT:["علامة ترقيم","؟"], SCONJ:["أداة ربط تابعة","أن"],
 SYM:["رمز","%"], VERB:["فعل","يكتب"], X:["أخرى أو غير محدّدة","xyz"]
};
for (const [tag,[ar,example]] of Object.entries(lexicon)) {
 const tr=el("tr");
 for(const v of [tag,names[tag],ar,example]) tr.append(el("td",v));
 $("tagsGuide").append(tr);
}
// Utiliser les étapes alignées sur le segment initial, même quand il se scinde.
function inspectWord(row) {
 $("wordTitle").textContent = "Segment "+(row.i+1)+" · "+row.word;
 const body=$("wordInfo");
 body.replaceChildren(el("p",row.changed?"Modifié par le filtre sélectionné":"Identique à la prédiction brute"));
 for (const [key,title] of Object.entries(titles)) {
   const box=el("div","","reading");
   box.append(el("b",title));
   for(const [word,tag] of row.parts[key]) {
     const line=el("div");
     line.append(el("bdi",word),"  ",badge(tag)," ",names[tag]," · ",el("bdi",lexicon[tag][0]));
     box.append(line);
   }
   body.append(box);
   if(key===version.value) break;
 }
 // Les motifs du moteur sont affichés uniquement lorsque l’indice est attribuable.
 for(const node of $("why").children) {
   if(version.value==="brut") break;
   const n=node.querySelector(".locations");
   if(n && n.textContent.slice(3).split(", ").includes(String(row.i+1)))
     body.append(el("p",node.querySelector("span").textContent));
 }
 $("inspect").showModal();
}
// Afficher l’aide au clic et au clavier sans changer le réglage choisi.
for (const [id,description] of Object.entries({
 encoder:"L’encodeur transforme le texte en vecteurs. CAMeLBERT lit les deux directions et Qwen exploite le contexte gauche.",
 head:"Le MLP classe chaque vecteur. Le BiLSTM tient également compte de la suite des segments dans les deux directions.",
 version:"Viterbi recherche une séquence cohérente. Le mode hybride ajoute le contexte et l’analyse morphologique d’AlKhalil."
})) {
 const info=el("button","ⓘ","info");
 info.title=description;
 info.setAttribute("aria-label","Aide pour "+$(id).parentElement.firstChild.textContent.trim());
 info.onclick=e=>{e.preventDefault();$("tips").open=true;$("settings").textContent=description;};
 $(id).parentElement.after(info);
}
$("settings").textContent="L’encodeur représente les mots, le classifieur prédit leurs catégories et le filtre révise les prédictions. Consultez le guide pour comparer les options.";
// Comparer les mêmes têtes sur les deux corpus sans arrondir avant la soustraction.
for(const [key,enc,headName,,,,score] of scores) {
 if(key!=="test") continue;
 const external=scores.find(r=>r[0]==="pud" && r[1]===enc && r[2]===headName)[6];
 const tr=el("tr"), fmt=n=>Number(n).toFixed(2).replace(".",",");
 for(const text of [enc+" · "+headName,fmt(score)+" %",fmt(external)+" %",fmt(external-score)+" pts"]) tr.append(el("td",text));
 $("cross").append(tr);
}
navigate("start");
countInput();
// Pictogrammes vectoriels intégrés pour une utilisation sans réseau.
for(const [id,path] of Object.entries({
 intro:"M3 11 12 3l9 8v10h-6v-7H9v7H3Z",
 home:"M16 10a6 6 0 1 1-12 0 6 6 0 1 1 12 0M15 15l6 6",
 eval:"M4 20V9m8 11V4m8 16v-7",
 help:"M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14"
})) $(id).insertAdjacentHTML("afterbegin",'<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="'+path+'"/></svg>');
