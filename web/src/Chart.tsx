import { useEffect, useRef } from "react";
import { init, use } from "echarts/core";
import { LineChart, BarChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { SVGRenderer } from "echarts/renderers";
import { label } from "./model";
use([LineChart, BarChart, GridComponent, TooltipComponent, SVGRenderer]);

type Point = { day: string; value: number | null };
export function Chart({
  points,
  unit,
  bars = false,
}: {
  points: Point[];
  unit: string;
  bars?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const ok = points.some((p) => p.value != null);
  useEffect(() => {
    if (!ref.current || !ok) return;
    const chart = init(ref.current, undefined, { renderer: "svg" });
    chart.setOption({
      animation: false,
      grid: { left: 39, right: 18, top: 15, bottom: 30 },
      tooltip: {
        trigger: "axis",
        renderMode: "richText",
        valueFormatter: (v: number) => v + " " + unit,
      },
      xAxis: {
        type: "category",
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: "#72768b", hideOverlap: true },
        data: points.map((p) => label(p.day)),
      },
      yAxis: {
        type: "value",
        scale: !bars,
        splitNumber: 4,
        axisLabel: { color: "#72768b" },
        splitLine: { lineStyle: { color: "#e6e7ef", type: "dashed" } },
      },
      series: [
        {
          type: bars ? "bar" : "line",
          smooth: false,
          showSymbol: points.length < 18,
          barMaxWidth: 32,
          itemStyle: { color: "#5046da", borderRadius: [5, 5, 0, 0] },
          lineStyle: { width: 3 },
          areaStyle: { opacity: 0.07 },
          data: points.map((p, i) =>
            bars && i === points.length - 1
              ? { value: p.value, itemStyle: { color: "#ed7154" } }
              : p.value,
          ),
        },
      ],
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(ref.current);
    return () => {
      observer.disconnect();
      chart.dispose();
    };
  }, [points, unit, bars, ok]);
  return ok ? (
    <div
      ref={ref}
      className="chart"
      role="img"
      aria-label={
        unit +
        " by date. " +
        points
          .map((p) => label(p.day) + " " + (p.value ?? "missing"))
          .join(", ")
      }
    />
  ) : (
    <p>No comparable records in this period.</p>
  );
}
