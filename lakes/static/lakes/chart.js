// Draws the level line against the normal range, using the points the view sends as JSON.
// The strip under the chart shows the whole period. Dragging it changes the window above.
(function () {
  const DAY = 24 * 60 * 60 * 1000;
  const SHORTEST = 14 * DAY;
  const LEFT = 56, RIGHT = 16;

  const box = document.getElementById("chart");
  const strip = document.getElementById("strip");
  const buttons = document.querySelectorAll(".ranges button");
  const shown = document.getElementById("shown");
  const points = JSON.parse(document.getElementById("points").textContent)
    .map((p) => ({ ...p, time: Date.parse(p.date) }));

  const begin = points[0].time;
  const end = Math.max(points[points.length - 1].time, begin + DAY);
  let from = begin, to = end;   // the window on show
  let selected = null;          // the point being read, if any

  const format = (time, options) =>
    new Date(time).toLocaleDateString("en-US", { timeZone: "UTC", ...options });
  const longDate = (time) => format(time, { month: "short", day: "numeric", year: "numeric" });
  const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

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
    const byWeek = last - first <= 70 * DAY;
    if (byWeek) {
      for (let t = last; t >= first; t -= 7 * DAY) ticks.unshift(t);
    } else {
      const day = new Date(first);
      for (let m = day.getUTCMonth() + 1; ; m++) {
        const month = Date.UTC(day.getUTCFullYear(), m, 1);
        if (month > last) break;
        ticks.push(month);
      }
    }
    const every = Math.ceil(ticks.length / Math.max(1, Math.floor(width / 60)));
    return ticks.filter((_, i) => (ticks.length - 1 - i) % every === 0).map((time) => {
      if (byWeek) return [time, format(time, { month: "short", day: "numeric" })];
      const january = new Date(time).getUTCMonth() === 0;
      return [time, january ? format(time, { year: "numeric" }) : format(time, { month: "short" })];
    });
  }

  // The shape between two edges, one per run of days.
  function area(svg, name, list, x, y, topEdge, bottomEdge) {
    for (const run of runs(list)) {
      const upper = run.map((p) => `${x(p.time)},${y(topEdge(p))}`);
      const lower = run.map((p) => `${x(p.time)},${y(bottomEdge(p))}`).reverse();
      add(svg, "path", { class: name, d: `M${upper.concat(lower).join("L")}Z` });
    }
  }

  function line(svg, name, list, x, y) {
    for (const run of runs(list)) {
      const path = run.map((p) => `${x(p.time)},${y(p.level)}`);
      if (path.length === 1) path.push(path[0]);
      add(svg, "path", { class: name, d: `M${path.join("L")}` });
    }
  }

  function compare(p) {
    if (p.level < p.low) return `${(p.low - p.level).toFixed(2)} ft below normal`;
    if (p.level > p.high) return `${(p.level - p.high).toFixed(2)} ft above normal`;
    return "In the normal range";
  }

  function drawChart() {
    const width = box.clientWidth;
    const height = width < 500 ? 280 : 380;
    const top = 16, bottom = 30;
    const focused = box.contains(document.activeElement);
    box.replaceChildren();

    const view = points.filter((p) => p.time >= from - DAY / 2 && p.time <= to + DAY / 2);
    const svg = add(box, "svg", {
      width, height, tabindex: 0, role: "img",
      "aria-label": "Chart of daily water level against the normal range. Use the left and right arrow keys to read each day.",
    });
    if (!view.length) {
      add(svg, "text", { x: width / 2, y: height / 2, "text-anchor": "middle" }, "No readings for these dates");
      return;
    }

    const values = view.flatMap((p) => [p.level, p.low, p.high]).filter((v) => v !== null);
    const min = Math.min(...values), max = Math.max(...values);
    const step = roundStep(Math.max(max - min, 0.5));
    const yMin = Math.floor(min / step) * step;
    const yMax = Math.max(Math.ceil(max / step) * step, yMin + step);
    const x = (time) => LEFT + ((time - from) / (to - from)) * (width - LEFT - RIGHT);
    const y = (level) => top + ((yMax - level) / (yMax - yMin)) * (height - top - bottom);

    const decimals = Math.max(0, -Math.floor(Math.log10(step)));
    for (let i = 0; yMin + i * step <= yMax + step / 2; i++) {
      const level = yMin + i * step;
      add(svg, "line", { class: "grid", x1: LEFT, x2: width - RIGHT, y1: y(level), y2: y(level) });
      add(svg, "text", { x: LEFT - 10, y: y(level) + 4, "text-anchor": "end" }, level.toFixed(decimals));
    }
    for (const [time, text] of dateTicks(from, to, width - LEFT - RIGHT)) {
      add(svg, "line", { class: "grid", x1: x(time), x2: x(time), y1: height - bottom, y2: height - bottom + 5 });
      add(svg, "text", { x: Math.min(x(time), width - 22), y: height - 8, "text-anchor": "middle" }, text);
    }

    const compared = view.filter((p) => p.low !== null);
    area(svg, "band", compared, x, y, (p) => p.high, (p) => p.low);
    area(svg, "under", compared, x, y, (p) => p.low, (p) => Math.min(p.level, p.low));
    area(svg, "over", compared, x, y, (p) => Math.max(p.level, p.high), (p) => p.high);
    line(svg, "level-line", view, x, y);

    const crosshair = add(svg, "line", { class: "crosshair", y1: top, y2: height - bottom });
    const dot = add(svg, "circle", { class: "dot", r: 5 });
    const tip = document.createElement("div");
    tip.className = "tip";
    tip.setAttribute("aria-live", "polite");
    box.appendChild(tip);

    function show(index) {
      selected = index;
      const p = view[index === null ? view.length - 1 : index];
      dot.setAttribute("cx", x(p.time));
      dot.setAttribute("cy", y(p.level));
      crosshair.style.display = tip.style.display = index === null ? "none" : "block";
      if (index === null) return;
      crosshair.setAttribute("x1", x(p.time));
      crosshair.setAttribute("x2", x(p.time));
      const rows = [["strong", `${p.level.toFixed(2)} ft`], ["span", longDate(p.time)]];
      if (p.low !== null) {
        rows.push(["b", compare(p)]);
        rows.push(["span", `Normal: ${p.low.toFixed(2)} to ${p.high.toFixed(2)}`]);
      }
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
      view.forEach((p, i) => {
        if (Math.abs(x(p.time) - mouse) < Math.abs(x(view[nearest].time) - mouse)) nearest = i;
      });
      show(nearest);
    });
    svg.addEventListener("pointerleave", () => show(null));
    svg.addEventListener("blur", () => show(null));
    svg.addEventListener("focus", () => { if (selected === null) show(view.length - 1); });
    svg.addEventListener("keydown", (event) => {
      const move = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
      if (!move) return;
      event.preventDefault();
      show(clamp((selected === null ? view.length - 1 : selected) + move, 0, view.length - 1));
    });
    show(null);
    if (focused) svg.focus();
  }

  // The strip is built once per width. Moving the window only moves its shapes.
  let moveStrip = () => {};

  function drawStrip() {
    const width = strip.clientWidth, height = 64;
    const right = width - RIGHT;
    strip.replaceChildren();
    const x = (time) => LEFT + ((time - begin) / (end - begin)) * (right - LEFT);
    const levels = points.map((p) => p.level);
    const min = Math.min(...levels), range = Math.max(Math.max(...levels) - min, 0.5);
    const y = (level) => 8 + (1 - (level - min) / range) * (height - 16);

    const svg = add(strip, "svg", { width, height });
    add(svg, "rect", { class: "strip-back", x: LEFT, y: 0, width: right - LEFT, height, rx: 6 });
    line(svg, "strip-line", points, x, y);
    const before = add(svg, "rect", { class: "strip-dim", x: LEFT, y: 0, height });
    const after = add(svg, "rect", { class: "strip-dim", y: 0, height });
    const pane = add(svg, "rect", { class: "strip-window", y: 1, height: height - 2, rx: 6 });

    const handles = ["from", "to"].map((side) => {
      const handle = add(svg, "g", {
        class: "handle", tabindex: 0, role: "slider",
        "aria-label": side === "from" ? "First day shown" : "Last day shown",
        "aria-valuemin": 0, "aria-valuemax": Math.round((end - begin) / DAY),
      });
      add(handle, "rect", { class: "handle-hit", x: -16, y: 0, width: 32, height });
      add(handle, "rect", { class: "handle-bar", x: -5, y: height / 2 - 15, width: 10, height: 30, rx: 5 });
      return handle;
    });

    moveStrip = () => {
      before.setAttribute("width", x(from) - LEFT);
      after.setAttribute("x", x(to));
      after.setAttribute("width", right - x(to));
      pane.setAttribute("x", x(from));
      pane.setAttribute("width", x(to) - x(from));
      [from, to].forEach((time, i) => {
        handles[i].setAttribute("transform", `translate(${x(time)} 0)`);
        handles[i].setAttribute("aria-valuenow", Math.round((time - begin) / DAY));
        handles[i].setAttribute("aria-valuetext", longDate(time));
      });
    };

    const perPixel = (end - begin) / (right - LEFT);
    function drag(target, move) {
      target.addEventListener("pointerdown", (event) => {
        event.preventDefault();
        target.setPointerCapture(event.pointerId);
        const start = event.clientX, was = [from, to];
        const onMove = (e) => move((e.clientX - start) * perPixel, was);
        const stop = () => {
          target.removeEventListener("pointermove", onMove);
          target.removeEventListener("pointerup", stop);
          target.removeEventListener("pointercancel", stop);
        };
        target.addEventListener("pointermove", onMove);
        target.addEventListener("pointerup", stop);
        target.addEventListener("pointercancel", stop);
      });
    }
    const slide = (by, [a, b]) => {
      const start = clamp(a + by, begin, end - (b - a));
      setWindow(start, start + (b - a));
    };
    const shortest = Math.min(SHORTEST, end - begin);
    const moveFrom = (by, [a, b]) => setWindow(clamp(a + by, begin, b - shortest), b);
    const moveTo = (by, [a, b]) => setWindow(a, clamp(b + by, a + shortest, end));
    drag(pane, slide);
    drag(handles[0], moveFrom);
    drag(handles[1], moveTo);

    handles.forEach((handle, i) => handle.addEventListener("keydown", (event) => {
      const days = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, PageDown: -30, PageUp: 30 }[event.key];
      if (!days) return;
      event.preventDefault();
      (i === 0 ? moveFrom : moveTo)(days * DAY, [from, to]);
    }));
    moveStrip();
  }

  let waiting = false;
  function setWindow(a, b) {
    from = a;
    to = b;
    if (waiting) return;
    waiting = true;
    requestAnimationFrame(() => {
      waiting = false;
      selected = null;
      update();
    });
  }

  function update() {
    moveStrip();
    drawChart();
    shown.textContent = `${longDate(from)} to ${longDate(to)}`;
    const days = Math.round((to - from) / DAY);
    buttons.forEach((button) => {
      const all = Math.round((end - begin) / DAY);
      const wanted = Number(button.dataset.days) || all;
      // With a short history, "90 days" would show the same thing as "All"
      button.disabled = wanted > all;
      button.setAttribute("aria-pressed", Math.abs(to - end) < DAY / 2 && days === wanted);
    });
  }

  buttons.forEach((button) => button.addEventListener("click", () => {
    const days = Number(button.dataset.days) || Infinity;
    setWindow(Math.max(begin, end - days * DAY), end);
  }));

  function drawAll() {
    drawStrip();
    update();
  }
  drawAll();
  let drawnWidth = box.clientWidth;
  new ResizeObserver(() => {
    if (box.clientWidth === drawnWidth) return;
    drawnWidth = box.clientWidth;
    drawAll();
  }).observe(box);
})();
