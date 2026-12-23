/* wg client-side search. No dependencies; loads /search-index.json on first use.
 * normalize() must stay in step with core/search.py:normalize(). */
(function () {
  "use strict";

  var LETTERS = {
    "\u064A": "\u06CC", "\u0649": "\u06CC", "\u0643": "\u06A9", "\u0629": "\u0647",
    "\u06C0": "\u0647", "\u0623": "\u0627", "\u0625": "\u0627", "\u0622": "\u0627",
    "\u0671": "\u0627", "\u0624": "\u0648"
  };
  var MAX_RESULTS = 10;

  function normalize(text) {
    var value = String(text == null ? "" : text);
    if (value.normalize) { value = value.normalize("NFKC"); }
    value = value.toLowerCase();
    value = value.replace(/[\u064B-\u065F\u0670\u0640]/g, "");
    value = value.replace(/[\u200C\u200D\u00A0\u200F\u200E]/g, " ");
    value = value.replace(/[\u06F0-\u06F9]/g, function (d) { return String(d.charCodeAt(0) - 0x06F0); });
    value = value.replace(/[\u0660-\u0669]/g, function (d) { return String(d.charCodeAt(0) - 0x0660); });
    value = value.replace(/[\u0622\u0623\u0624\u0625\u0629\u0643\u0649\u064A\u0671\u06C0]/g, function (c) {
      return LETTERS[c];
    });
    return value.replace(/\s+/g, " ").trim();
  }

  var PERSIAN_LETTER = /[ء-يٱ-ۓ]/;
  var LATIN_OR_DIGIT = /[a-z0-9]/;

  function compactWithStartsNormalized(normalized) {
    var value = normalized.replace(
      /(^| )به (?=[ء-يٱ-ۓ])/g,
      "$1ب"
    );
    var out = "";
    var starts = Object.create(null);
    var afterBreak = true;
    for (var i = 0; i < value.length; i++) {
      var ch = value.charAt(i);
      if (ch === " ") {
        var prevPersian = i > 0 && PERSIAN_LETTER.test(value.charAt(i - 1));
        var j = i;
        while (j < value.length && value.charAt(j) === " ") { j++; }
        var nextPersian = j < value.length && PERSIAN_LETTER.test(value.charAt(j));
        afterBreak = true;
        if (prevPersian && nextPersian) {
          i = j - 1;
          continue;
        }
        out += ch;
        continue;
      }
      if (afterBreak) {
        if (PERSIAN_LETTER.test(ch)) {
          starts[out.length] = true;
          afterBreak = false;
        } else {
          afterBreak = !LATIN_OR_DIGIT.test(ch);
        }
      }
      out += ch;
    }
    return { text: out, starts: starts };
  }

  function hasCompactWordMatch(compactText, starts, needle) {
    if (!needle) { return false; }
    var from = 0;
    var limit = compactText.length - needle.length;
    while (from <= limit) {
      var at = compactText.indexOf(needle, from);
      if (at === -1) { return false; }
      if (starts[at]) { return true; }
      from = at + 1;
    }
    return false;
  }

  function compact(text) {
    return compactWithStartsNormalized(normalize(text)).text;
  }

  function prepare(pages) {
    return pages.map(function (page) {
      var title = normalize(page.t);
      var text = normalize([page.s || "", (page.k || []).join(" "), page.x || ""].join(" "));
      var compactTitle = compactWithStartsNormalized(title);
      var compactText = compactWithStartsNormalized(text);
      return {
        page: page,
        title: title,
        text: text,
        compactTitle: compactTitle.text,
        titleStarts: compactTitle.starts,
        compactText: compactText.text,
        textStarts: compactText.starts
      };
    });
  }

  function search(entries, query) {
    var terms = normalize(query).split(" ").filter(Boolean);
    if (!terms.length) { return []; }
    var found = [];
    entries.forEach(function (entry, position) {
      var score = 0;
      for (var i = 0; i < terms.length; i++) {
        var term = terms[i];
        var weight = 1;
        var inTitle = entry.title.indexOf(term) !== -1;
        var inText = entry.text.indexOf(term) !== -1;
        var compactTitleHit = false;
        if (!inTitle && !inText) {
          compactTitleHit = hasCompactWordMatch(entry.compactTitle, entry.titleStarts, term);
          inTitle = compactTitleHit;
          inText = hasCompactWordMatch(entry.compactText, entry.textStarts, term);
        } else if (!inTitle) {
          compactTitleHit = hasCompactWordMatch(entry.compactTitle, entry.titleStarts, term);
          inTitle = compactTitleHit;
        }
        if (!inTitle && !inText && term === "به" && i + 1 < terms.length && PERSIAN_LETTER.test(terms[i + 1].charAt(0))) {
          var contracted = "ب" + terms[i + 1];
          compactTitleHit = hasCompactWordMatch(entry.compactTitle, entry.titleStarts, contracted);
          inTitle = compactTitleHit;
          inText = hasCompactWordMatch(entry.compactText, entry.textStarts, contracted);
          if (inTitle || inText) {
            term = contracted;
            weight = 2;
            i += 1;
          }
        }
        if (!inTitle && !inText) { return; }
        score += weight * ((inTitle ? 10 : 0) + (inText ? 1 : 0));
        if (entry.title.indexOf(term) === 0 || (compactTitleHit && entry.compactTitle.indexOf(term) === 0)) {
          score += 5;
        }
      }
      found.push({ entry: entry, score: score, position: position });
    });
    found.sort(function (a, b) { return b.score - a.score || a.position - b.position; });
    return found;
  }

  function snippet(page, query) {
    var source = page.s || page.x || "";
    if (!page.x) { return source.slice(0, 160); }
    var first = normalize(query).split(" ")[0] || "";
    var at = normalize(page.x).indexOf(first);
    if (page.s || at < 0) { return source.slice(0, 160); }
    var start = Math.max(0, at - 60);
    return (start ? "…" : "") + page.x.slice(start, start + 160) + "…";
  }

  function format(template, values) {
    return String(template || "").replace(/\{(\w+)\}/g, function (all, key) {
      return Object.prototype.hasOwnProperty.call(values, key) ? values[key] : all;
    });
  }

  function setup(box) {
    var input = box.querySelector("input[type=search]");
    var status = box.querySelector("[role=status]");
    var list = box.querySelector("ul");
    var lang = document.documentElement.lang || "en";
    var numbers = window.Intl ? new Intl.NumberFormat(lang) : { format: String };
    var entries = null;
    var loading = null;
    var timer = null;

    function load() {
      if (!loading) {
        status.textContent = box.getAttribute("data-msg-loading") || "";
        loading = fetch(box.getAttribute("data-index"), { credentials: "same-origin" })
          .then(function (response) {
            if (!response.ok) { throw new Error(String(response.status)); }
            return response.json();
          })
          .then(function (index) { entries = prepare(index.pages || []); status.textContent = ""; })
          .catch(function () { loading = null; status.textContent = box.getAttribute("data-msg-error") || ""; });
      }
      return loading;
    }

    function show() {
      var query = input.value.trim();
      list.textContent = "";
      if (!query) { list.hidden = true; status.textContent = ""; return; }
      if (!entries) { load().then(function () { if (entries) { show(); } }); return; }
      var found = search(entries, query);
      var values = { query: query, count: numbers.format(found.length) };
      status.textContent = format(box.getAttribute(found.length ? "data-msg-count" : "data-msg-none"), values);
      found.slice(0, MAX_RESULTS).forEach(function (hit) {
        var page = hit.entry.page;
        var item = document.createElement("li");
        item.className = "wg-search__result";
        var link = document.createElement("a");
        link.href = page.u;
        link.textContent = page.t;
        item.appendChild(link);
        var text = snippet(page, query);
        if (text) {
          var p = document.createElement("p");
          p.textContent = text;
          item.appendChild(p);
        }
        list.appendChild(item);
      });
      list.hidden = found.length === 0;
    }

    input.addEventListener("focus", load);
    input.addEventListener("input", function () {
      window.clearTimeout(timer);
      timer = window.setTimeout(show, 120);
    });
    input.addEventListener("keydown", function (event) {
      if (event.key === "Escape") { input.value = ""; show(); }
      if (event.key === "Enter") {
        event.preventDefault();
        var first = list.querySelector("a");
        if (first) { first.focus(); }
      }
    });
    box.hidden = false;
  }

  var api = { normalize: normalize, compact: compact, search: search, prepare: prepare };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
  if (typeof document === "undefined") { return; }
  function start() {
    var boxes = document.querySelectorAll("[data-wg-search]");
    for (var i = 0; i < boxes.length; i++) { setup(boxes[i]); }
  }
  if (document.readyState === "loading") { document.addEventListener("DOMContentLoaded", start); }
  else { start(); }
}());
