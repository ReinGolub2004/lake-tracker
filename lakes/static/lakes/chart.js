// Draws the level line over the normal range, using the points the view sends as JSON.
(function () {
  const DAY = 24 * 60 * 60 * 1000;
  const box = document.getElementById("chart");
  const points = JSON.parse(document.getElementById("points").textContent)
    .map((p) => ({ ...p, time: Date.parse(p.date) }));

  const format = (time, options) =>
    new Date(time).toLocaleDateString("en-US", { timeZone: "UTC", ...options });

  function add(parent, name, attributes, text) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", name);
    for (const key in attributes) node.setAttribute(key, attributes[key]);
    if (text !== undefined) node.textContent = text;
    parent.appendChild(node);
    return node;
  }

  // Split into runs of back-to-back days, so missing days show as gaps.
  function runs(list) {
    const result = [];
    list.forEach((p, i) => {
      if (i === 0 || p.time - list[i - 1].time > DAY) result.push([]);
      result[result.length - 1].push(p);
    });
    return result;
  }

  // A round step (0.1, 0.2, 0.5, 1, 2, 5...) that gives about five lines.
  function roundStep(range) {
    const rough = range / 5;
    const power = 10 ** Math.floor(Math.log10(rough));
    return [1, 2, 5, 10].find((n) => n * power >= rough) * power;
  }

  function dateTicks(first, last, width) {
    const ticks = [];
    if (last - first <= 45 * DAY) {
      for (let t = last; t >= first; t -= 7 * DAY) ticks.unshift(t);
    } else {
      const day = new Date(first);
      let month = Date.UTC(day.getUTCFullYear(), day.getUTCMonth() + 1, 1);
      while (month <= last) {
        ticks.push(month);
        const d = new Date(month);
        month = Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1);
      }
    }
    const every = Math.ceil(ticks.length / Math.max(1, Math.floor(width / 60)));
    return ticks.filter((_, i) => (ticks.length - 1 - i) % every === 0);
  }

  let selected = null;

  function draw() {
    const width = box.clientWidth;
    const height = width < 500 ? 260 : 340;
    const left = 56, right = 14, top = 12, bottom = 30;
    box.replaceChildren();

    const values = points.flatMap((p) => [p.level, p.low, p.high]).filter((v) => v !== null);
    const min = Math.min(...values), max = Math.max(...values);
    const step = roundStep(Math.max(max - min, 0.5));
    const yMin = Math.floor(min / step) * step, yMax = Math.ceil(max / step) * step || 1;
    const first = points[0].time, last = points[points.length - 1].time;
    const x = (time) => left + ((time - first) / Math.max(last - first, DAY)) * (width - left - right);
    const y = (level) => top + ((yMax - level) / Math.max(yMax - yMin, step)) * (height - top - bottom);

    const svg = add(box, "svg", {
      width, height, tabindex: 0, role: "img",
      "aria-label": "Chart of daily water level against the normal range. Use the left and right arrow keys to read each day.",
    });

    const decimals = Math.max(0, -Math.floor(Math.log10(step)));
    for (let i = 0; yMin + i * step <= yMax + step / 2; i++) {
      const level = yMin + i * step;
      add(svg, "line", { class: "grid", x1: left, x2: width - right, y1: y(level), y2: y(level) });
      add(svg, "text", { x: left - 10, y: y(level) + 4, "text-anchor": "end" }, level.toFixed(decimals));
    }
    for (const time of dateTicks(first, last, width - left - right)) {
      const options = last - first <= 45 * DAY ? { month: "short", day: "numeric" } : { month: "short" };
      add(svg, "text", { x: Math.min(x(time), width - 20), y: height - 8, "text-anchor": "middle" }, format(time, options));
    }

    for (const run of runs(points.filter((p) => p.low !== null))) {
      const high = run.map((p) => `${x(p.time)},${y(p.high)}`);
      const low = run.map((p) => `${x(p.time)},${y(p.low)}`).reverse();
      add(svg, "path", { class: "band", d: `M${high.concat(low).join("L")}Z` });
    }
    for (const run of runs(points)) {
      const line = run.map((p) => `${x(p.time)},${y(p.level)}`);
      if (line.length === 1) line.push(line[0]);
      add(svg, "path", { class: "level-line", d: `M${line.join("L")}` });
    }

    const crosshair = add(svg, "line", { class: "crosshair", y1: top, y2: height - bottom });
    const dot = add(svg, "circle", { class: "dot", r: 5 });
    const tip = document.createElement("div");
    tip.className = "tip";
    tip.setAttribute("aria-live", "polite");
    box.appendChild(tip);

    function show(index) {
      selected = index;
      const p = points[index === null ? points.length - 1 : index];
      dot.setAttribute("cx", x(p.time));
      dot.setAttribute("cy", y(p.level));
      crosshair.style.display = tip.style.display = index === null ? "none" : "block";
      if (index === null) return;
      crosshair.setAttribute("x1", x(p.time));
      crosshair.setAttribute("x2", x(p.time));
      const rows = [
        ["strong", `${p.level.toFixed(2)} ft`],
        ["span", format(p.time, { month: "short", day: "numeric", year: "numeric" })],
      ];
      if (p.low !== null) rows.push(["span", `Normal: ${p.low.toFixed(2)} to ${p.high.toFixed(2)}`]);
      tip.replaceChildren(...rows.map(([tag, text]) => {
        const node = document.createElement(tag);
        node.textContent = text;
        return node;
      }));
      const beside = x(p.time) + 14;
      const fits = beside + tip.offsetWidth <= width;
      tip.style.left = `${fits ? beside : Math.max(0, x(p.time) - 14 - tip.offsetWidth)}px`;
    }

    svg.addEventListener("pointermove", (event) => {
      const mouse = event.clientX - svg.getBoundingClientRect().left;
      let nearest = 0;
      points.forEach((p, i) => {
        if (Math.abs(x(p.time) - mouse) < Math.abs(x(points[nearest].time) - mouse)) nearest = i;
      });
      show(nearest);
    });
    svg.addEventListener("pointerleave", () => show(null));
    svg.addEventListener("blur", () => show(null));
    svg.addEventListener("focus", () => { if (selected === null) show(points.length - 1); });
    svg.addEventListener("keydown", (event) => {
      const move = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
      if (!move) return;
      event.preventDefault();
      const from = selected === null ? points.length - 1 : selected;
      show(Math.min(points.length - 1, Math.max(0, from + move)));
    });
    show(null);
  }

  draw();
  let drawnWidth = box.clientWidth;
  new ResizeObserver(() => {
    if (box.clientWidth === drawnWidth) return;
    drawnWidth = box.clientWidth;
    draw();
  }).observe(box);
})();
