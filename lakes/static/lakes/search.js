// Searches every lake as you type. Django picks the matches; this shows them.
(function () {
  const box = document.getElementById("search");
  const found = document.getElementById("found");
  const results = document.getElementById("results");
  const all = document.getElementById("all");
  const hint = found.textContent;
  let timer = null;
  let latest = 0;

  function add(parent, tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    parent.appendChild(node);
    return node;
  }

  function show(lake) {
    const row = add(results, "article", "lake");
    const place = add(row, "div", "place");
    const link = add(add(place, "h3"), "a", "", lake.name);
    link.href = `/lakes/${lake.id}/`;
    add(place, "p", "where", [lake.county, lake.state].filter(Boolean).join(", "));

    if (lake.level === null) {
      add(row, "p", "empty", lake.tracked ? "No water level yet" : "No public water level");
      return;
    }
    const level = add(row, "div", "level");
    add(add(level, "p", "value", `${lake.level.toFixed(2)} `), "span", "", "ft");
    add(level, "p", "", lake.date);
    if (lake.compared) {
      const compare = add(row, "div", `compare ${lake.label.toLowerCase().replace(/ /g, "-")}`);
      add(compare, "p", "label", lake.label);
    } else {
      add(row, "p", "wait", "Not enough past years to compare yet");
    }
  }

  async function search() {
    const words = box.value.trim();
    const mine = ++latest;
    if (words.length < 2) {
      results.replaceChildren();
      all.hidden = false;
      found.textContent = hint;
      return;
    }
    try {
      const response = await fetch(`/search/?q=${encodeURIComponent(words)}`);
      if (!response.ok) throw new Error(response.status);
      const data = await response.json();
      if (mine !== latest) return;  // a newer search has started
      results.replaceChildren();
      data.lakes.forEach(show);
      all.hidden = true;
      const count = data.lakes.length;
      found.textContent = data.more
        ? `Showing the first ${count}. Add a state or county to narrow it down, like "mud lake mi".`
        : `${count} ${count === 1 ? "lake" : "lakes"} found`;
    } catch (error) {
      if (mine === latest) found.textContent = "Search isn't working right now. Try again in a moment.";
    }
  }

  // Wait until typing pauses, so there isn't a request for every letter
  box.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(search, 200);
  });
  box.form.addEventListener("submit", (event) => {
    event.preventDefault();
    search();
  });
  if (box.value) search();
})();
