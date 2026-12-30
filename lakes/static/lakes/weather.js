// Gets a lake's weather after the page has loaded, so a slow answer from NASA
// never holds up the water level.
(function () {
  const section = document.getElementById("weather");
  const note = document.getElementById("weather-note");
  const body = document.getElementById("weather-body");

  function el(parent, tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    parent.appendChild(node);
    return node;
  }
  function svgEl(parent, name, attributes, text) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", name);
    for (const key in attributes) node.setAttribute(key, attributes[key]);
    if (text !== undefined) node.textContent = text;
    parent.appendChild(node);
    return node;
  }
  const day = (text, options) =>
    new Date(`${text}T12:00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", ...options });

  // The bar that shows where a number sits among past years
  function compare(item) {
    const row = el(body, "article", "lake");
    const place = el(row, "div", "place");
    el(place, "h3", "", item.name);
    const value = el(row, "div", "level");
    const big = el(value, "p", "value", `${item.now} `);
    el(big, "span", "", item.unit);
    el(value, "p", "", `Usually ${item.usual} ${item.unit}`);
    // Low water is orange and high water is blue. Heat goes the other way: warm is orange.
    const [under, over] = item.unit === "°F" ? ["high", "low"] : ["low", "high"];
    const side = item.percentile < 25 ? under : item.percentile > 75 ? over : "normal";
    const box = el(row, "div", `compare ${side}`);
    el(box, "p", "label", item.words);
    const scale = el(box, "div", "scale");
    scale.setAttribute("aria-hidden", "true");
    el(scale, "span", "marker").style.left = `${item.percentile}%`;
    el(box, "p", "", `Higher than ${item.percentile}% of past years`);
  }

  // Two small charts that share the same days: temperature, then rain
  function charts(days) {
    const wrap = el(body, "div", "weather-charts");
    const parts = [
      { title: "High and low each day, °F", bar: (d) => [d.low, d.high], name: "temperature", zero: false, unit: "" },
      { title: "Rain each day, inches", bar: (d) => [0, d.rain], name: "rain", zero: true, unit: " in" },
    ].map((part) => {
      el(wrap, "h3", "", part.title);
      const box = el(wrap, "div", "chart");
      return { ...part, box };
    });
    const tips = parts.map(({ box }) => el(box, "div", "tip"));

    function draw() {
      parts.forEach((part, which) => {
        const { box } = part;
        const width = box.clientWidth, height = which ? 130 : 180, left = 40, right = 8, top = 10, bottom = 26;
        box.querySelector("svg")?.remove();
        const svg = svgEl(box, "svg", { width, height, role: "img", "aria-label": `${part.title}, past 30 days` });
        const bars = days.map(part.bar);
        const numbers = bars.flat().filter((n) => n !== null);
        let low = part.zero ? 0 : Math.floor(Math.min(...numbers) / 10) * 10;
        let high = part.zero ? Math.max(1, Math.ceil(Math.max(...numbers))) : Math.ceil(Math.max(...numbers) / 10) * 10;
        const y = (n) => top + ((high - n) / (high - low)) * (height - top - bottom);
        const slot = (width - left - right) / days.length;
        const steps = part.zero ? 2 : 4;
        for (let i = 0; i <= steps; i++) {
          const n = low + ((high - low) * i) / steps;
          svgEl(svg, "line", { class: "grid", x1: left, x2: width - right, y1: y(n), y2: y(n) });
          svgEl(svg, "text", { x: left - 8, y: y(n) + 4, "text-anchor": "end" }, part.zero ? n.toFixed(high > 2 ? 0 : 1) : Math.round(n));
        }
        days.forEach((d, i) => {
          const [from, to] = bars[i];
          const x = left + i * slot;
          if (from !== null && to !== null && (to > from)) {
            const tall = Math.max(2, y(from) - y(to));
            svgEl(svg, "rect", {
              class: `bar-${part.name}`, x: x + slot * 0.15, width: slot * 0.7, y: y(from) - tall, height: tall,
              rx: Math.min(3, slot * 0.3, tall / 2),
            });
          }
          if ((days.length - 1 - i) % (width < 500 ? 10 : 7) === 0) {
            svgEl(svg, "text", { x: Math.min(x + slot / 2, width - 22), y: height - 6, "text-anchor": "middle" }, day(d.date, { month: "short", day: "numeric" }));
          }
        });
        svg.addEventListener("pointermove", (event) => {
          const i = Math.floor((event.clientX - svg.getBoundingClientRect().left - left) / slot);
          if (i < 0 || i >= days.length) return hide();
          tell(i, slot, left);
        });
        svg.addEventListener("pointerleave", hide);
      });
    }
    function hide() { tips.forEach((tip) => { tip.style.display = "none"; }); }
    function tell(i, slot, left) {
      const d = days[i];
      const say = [
        d.high === null || d.low === null ? "No data" : `${Math.round(d.high)}° high, ${Math.round(d.low)}° low`,
        d.rain === null ? "No data" : d.rain < 0.01 ? "No rain" : `${d.rain.toFixed(2)} in`,
      ];
      tips.forEach((tip, n) => {
        tip.replaceChildren();
        el(tip, "strong", "", say[n]);
        el(tip, "span", "", day(d.date, { weekday: "short", month: "short", day: "numeric" }));
        tip.style.display = "block";
        const middle = left + (i + 0.5) * slot, wide = parts[n].box.clientWidth;
        tip.style.left = `${middle + 12 + tip.offsetWidth <= wide ? middle + 12 : Math.max(0, middle - 12 - tip.offsetWidth)}px`;
      });
    }
    hide();
    draw();
    let drawn = parts[0].box.clientWidth;
    new ResizeObserver(() => {
      if (parts[0].box.clientWidth === drawn) return;
      drawn = parts[0].box.clientWidth;
      draw();
    }).observe(parts[0].box);

    const more = el(wrap, "details");
    el(more, "summary", "", "Show the numbers");
    const table = el(more, "table");
    const head = el(el(table, "thead"), "tr");
    ["Date", "High", "Low", "Rain"].forEach((name) => el(head, "th", "", name));
    const rows = el(table, "tbody");
    const show = (n, places) => (n === null ? "" : n.toFixed(places));
    [...days].reverse().forEach((d) => {
      const row = el(rows, "tr");
      [day(d.date, { month: "short", day: "numeric" }), show(d.high, 0), show(d.low, 0), show(d.rain, 2)]
        .forEach((text) => el(row, "td", "", text));
    });
  }

  fetch(section.dataset.url)
    .then((response) => response.json())
    .then((data) => {
      if (data.error) throw new Error(data.error);
      const facts = [`Through ${day(data.date, { weekday: "short", month: "short", day: "numeric" })}`];
      if (data.wind_from) facts.push(`wind from the ${data.wind_from}`);
      if (data.pressure) facts.push(`pressure ${data.pressure.toFixed(2)}${data.pressure_trend ? ` and ${data.pressure_trend}` : ""}`);
      note.textContent = `${facts.join(", ")}. NASA's weather runs a few days behind.`;
      data.items.forEach(compare);
      charts(data.days);
    })
    .catch((error) => {
      note.textContent = error.message.startsWith("Weather") ? error.message : "Weather isn't available right now.";
    });
})();
