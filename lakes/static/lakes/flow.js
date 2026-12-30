// Draws the water leaving the dam, hour by hour, in the lake's own time zone.
(function () {
  const HOUR = 60 * 60 * 1000;
  const box = document.getElementById("flow-chart");
  const zone = box.dataset.zone;
  const points = JSON.parse(document.getElementById("flow-points").textContent)
    .map((p) => ({ time: Date.parse(p.time), flow: p.flow }));
  const last = points[points.length - 1];

  const say = (time, options) => new Date(time).toLocaleString("en-US", { timeZone: zone, ...options });
  const hour = (time) => say(time, { hour: "numeric" });
  const day = (time) => say(time, { weekday: "short", month: "short", day: "numeric" });
  const number = (flow) => Math.round(flow).toLocaleString("en-US");

  function add(parent, name, attributes, text) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", name);
    for (const key in attributes) node.setAttribute(key, attributes[key]);
    if (text !== undefined) node.textContent = text;
    parent.appendChild(node);
    return node;
  }

  // The headline: the newest hour, and the last day's high and low
  const recent = points.filter((p) => p.time > last.time - 24 * HOUR);
  const high = recent.reduce((a, b) => (b.flow > a.flow ? b : a));
  const low = recent.reduce((a, b) => (b.flow < a.flow ? b : a));
  const zoneName = new Intl.DateTimeFormat("en-US", { timeZone: zone, timeZoneName: "long" })
    .formatToParts(last.time).find((part) => part.type === "timeZoneName").value;
  document.getElementById("flow-now").textContent =
    `${number(last.flow)} at ${hour(last.time)}, ${day(last.time)}. ` +
    `Past day: highest ${number(high.flow)} at ${hour(high.time)}, lowest ${number(low.flow)} at ${hour(low.time)}. ${zoneName}.`;

  const table = document.getElementById("flow-table");
  [...recent].reverse().forEach((p) => {
    const row = table.insertRow();
    row.insertCell().textContent = `${day(p.time)}, ${hour(p.time)}`;
    row.insertCell().textContent = number(p.flow);
  });

  function roundStep(range) {
    const rough = range / 4;
    const power = 10 ** Math.floor(Math.log10(rough));
    return [1, 2, 2.5, 5, 10].find((n) => n * power >= rough) * power;
  }

  function draw() {
    const width = box.clientWidth, height = width < 500 ? 240 : 300;
    const left = 64, right = 16, top = 16, bottom = 30;
    box.replaceChildren();
    const first = points[0].time, end = last.time + HOUR;
    const most = Math.max(...points.map((p) => p.flow), 100);
    const step = roundStep(most);
    const yMax = Math.ceil(most / step) * step;
    const x = (time) => left + ((time - first) / (end - first)) * (width - left - right);
    const y = (flow) => top + (1 - flow / yMax) * (height - top - bottom);

    const svg = add(box, "svg", {
      width, height, tabindex: 0, role: "img",
      "aria-label": "Chart of hourly flow through the dam for the past week. Use the left and right arrow keys to read each hour.",
    });
    for (let flow = 0; flow <= yMax + step / 2; flow += step) {
      add(svg, "line", { class: "grid", x1: left, x2: width - right, y1: y(flow), y2: y(flow) });
      add(svg, "text", { x: left - 10, y: y(flow) + 4, "text-anchor": "end" }, number(flow));
    }

    // Name each day in the middle, with a line at midnight
    const every = width < 500 ? 2 : 1;
    const midnights = [];
    points.forEach((p, i) => {
      if (i && day(p.time) !== day(points[i - 1].time)) midnights.push(p.time);
    });
    midnights.forEach((time, i) => {
      add(svg, "line", { class: "grid", x1: x(time), x2: x(time), y1: top, y2: height - bottom + 5 });
      const middle = x(Math.min(time + 12 * HOUR, end));
      if (i % every === 0 && middle < width - 30) {
        add(svg, "text", { x: middle, y: height - 8, "text-anchor": "middle" }, say(time, { weekday: "short", day: "numeric" }));
      }
    });

    // Steps, not slopes: each number covers a whole hour. A missing hour leaves a gap.
    let run = [];
    const finish = () => {
      if (!run.length) return;
      const line = run.map((p) => `${x(p.time)},${y(p.flow)}L${x(p.time + HOUR)},${y(p.flow)}`).join("L");
      add(svg, "path", { class: "flow-area", d: `M${x(run[0].time)},${y(0)}L${line}L${x(run[run.length - 1].time + HOUR)},${y(0)}Z` });
      add(svg, "path", { class: "flow-line", d: `M${line}` });
      run = [];
    };
    points.forEach((p, i) => {
      if (i && p.time - points[i - 1].time > HOUR * 1.5) finish();
      run.push(p);
    });
    finish();

    const crosshair = add(svg, "line", { class: "crosshair", y1: top, y2: height - bottom });
    const dot = add(svg, "circle", { class: "dot", r: 5 });
    const tip = document.createElement("div");
    tip.className = "tip";
    tip.setAttribute("aria-live", "polite");
    box.appendChild(tip);
    let selected = null;

    function show(index) {
      selected = index;
      const p = points[index === null ? points.length - 1 : index];
      const middle = x(p.time + HOUR / 2);
      dot.setAttribute("cx", middle);
      dot.setAttribute("cy", y(p.flow));
      crosshair.style.display = tip.style.display = index === null ? "none" : "block";
      if (index === null) return;
      crosshair.setAttribute("x1", middle);
      crosshair.setAttribute("x2", middle);
      tip.replaceChildren(...[["strong", number(p.flow)], ["span", `${day(p.time)}, ${hour(p.time)}`]].map(([tag, text]) => {
        const node = document.createElement(tag);
        node.textContent = text;
        return node;
      }));
      const fits = middle + 14 + tip.offsetWidth <= width;
      tip.style.left = `${fits ? middle + 14 : Math.max(0, middle - 14 - tip.offsetWidth)}px`;
    }
    svg.addEventListener("pointermove", (event) => {
      const time = first + ((event.clientX - svg.getBoundingClientRect().left - left) / (width - left - right)) * (end - first) - HOUR / 2;
      let nearest = 0;
      points.forEach((p, i) => { if (Math.abs(p.time - time) < Math.abs(points[nearest].time - time)) nearest = i; });
      show(nearest);
    });
    svg.addEventListener("pointerleave", () => show(null));
    svg.addEventListener("blur", () => show(null));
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
  let drawn = box.clientWidth;
  new ResizeObserver(() => {
    if (box.clientWidth === drawn) return;
    drawn = box.clientWidth;
    draw();
  }).observe(box);
})();
