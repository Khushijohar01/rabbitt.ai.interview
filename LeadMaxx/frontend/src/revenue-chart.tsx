import { useEffect, useRef } from "react";

type Point = { month: string; spend: string; won_revenue: string };
const colors = ["#008477", "#b3623c"];

export function RevenueChart({ points, currency }: { points: Point[]; currency: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const element = canvas.current;
    const context = element?.getContext("2d");
    if (!element || !context) return;

    function draw() {
      if (!element || !context) return;
      const width = element.clientWidth;
      const height = element.clientHeight;
      if (!width || !height) return;
      const pixelRatio = Math.min(window.devicePixelRatio || 1, 2);
      element.width = width * pixelRatio;
      element.height = height * pixelRatio;
      context.scale(pixelRatio, pixelRatio);

      const series = [
        points.map(({ won_revenue }) => Number(won_revenue)),
        points.map(({ spend }) => Number(spend)),
      ];
      const rawMax = Math.max(1, ...series.flat());
      const magnitude = 10 ** Math.floor(Math.log10(rawMax / 4));
      const step = Math.ceil(rawMax / 4 / magnitude) * magnitude;
      const max = step * 4;
      const formatter = new Intl.NumberFormat("en-IN", { style: "currency", currency, notation: "compact", maximumFractionDigits: 1 });
      const top = 16;
      const bottom = height - 32;
      const left = width < 460 ? 52 : 66;
      const right = width - 16;
      const x = (index: number) => points.length === 1 ? (left + right) / 2 : left + index * (right - left) / (points.length - 1);
      const y = (amount: number) => bottom - (amount / max) * (bottom - top);

      context.font = "11px system-ui";
      context.fillStyle = "#546679";
      context.strokeStyle = "#e3eaf0";
      context.textAlign = "right";
      for (let tick = 0; tick <= 4; tick++) {
        const position = y(tick * step);
        context.fillText(formatter.format(tick * step), left - 8, position + 4);
        context.beginPath();
        context.moveTo(left, position);
        context.lineTo(right, position);
        context.stroke();
      }
      context.textAlign = "center";
      const labelEvery = Math.max(1, Math.ceil(points.length / Math.max(2, Math.floor((right - left) / 43))));
      const dateLabel = new Intl.DateTimeFormat("en", { month: "short", timeZone: "UTC" });
      points.forEach((point, index) => {
        if (index % labelEvery === 0) context.fillText(dateLabel.format(new Date(point.month)), x(index), bottom + 21);
      });

      function trace(values: number[]) {
        values.forEach((value, index) => {
          if (index === 0) context?.moveTo(x(index), y(value));
          else context?.lineTo(x(index), y(value));
        });
      }

      if (points.length > 1) {
        const area = context.createLinearGradient(0, top, 0, bottom);
        area.addColorStop(0, "rgba(0, 132, 119, 0.25)");
        area.addColorStop(1, "rgba(0, 132, 119, 0.02)");
        context.beginPath();
        trace(series[0]);
        context.lineTo(x(points.length - 1), bottom);
        context.lineTo(x(0), bottom);
        context.closePath();
        context.fillStyle = area;
        context.fill();
      }
      series.forEach((values, index) => {
        context.beginPath();
        context.strokeStyle = colors[index];
        context.lineWidth = 2.5;
        context.setLineDash(index === 0 ? [] : [6, 4]);
        trace(values);
        context.stroke();
        context.setLineDash([]);
        values.forEach((value, position) => {
          context.beginPath();
          context.arc(x(position), y(value), 3, 0, 2 * Math.PI);
          context.fillStyle = colors[index];
          context.fill();
        });
      });
    }

    const observer = new ResizeObserver(draw);
    observer.observe(element);
    draw();
    return () => observer.disconnect();
  }, [points, currency]);

  return (
    <figure className="revenue-chart">
      <figcaption className="chart-key">
        <span className="chart-key-revenue">Booked revenue</span>
        <span className="chart-key-spend">Marketing spend</span>
      </figcaption>
      <canvas ref={canvas} role="img" aria-label="Monthly booked revenue and marketing spend. Exact values are in the data table below." />
    </figure>
  );
}
