const dateTimeOptions: Intl.DateTimeFormatOptions = {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hour12: false,
};

const localDateTime = new Intl.DateTimeFormat("zh-CN", dateTimeOptions);
const zoneFormatters = new Map<string, Intl.DateTimeFormat>();
const numberFormat = new Intl.NumberFormat("zh-CN");
const percentFormat = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });

function formatterFor(timeZone: string): Intl.DateTimeFormat {
  let formatter = zoneFormatters.get(timeZone);
  if (!formatter) {
    formatter = new Intl.DateTimeFormat("zh-CN", { ...dateTimeOptions, timeZone });
    zoneFormatters.set(timeZone, formatter);
  }
  return formatter;
}

/** 按 ISO-8601 字符串渲染时间；提供 timeZone 时按业务时区转换。无效输入返回占位符。 */
export function formatDateTime(
  value: string | null | undefined,
  timeZone?: string,
): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.valueOf())) return "—";
  if (timeZone) {
    try {
      return formatterFor(timeZone).format(date);
    } catch {
      return localDateTime.format(date);
    }
  }
  return localDateTime.format(date);
}

export function formatNumber(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : numberFormat.format(value);
}

/** 0～1 的比率渲染为百分数；零分母返回「暂无数据」。 */
export function formatPercent(rate: number | null | undefined): string {
  if (rate === null || rate === undefined) return "暂无数据";
  return `${percentFormat.format(Math.round(rate * 10000) / 100)}%`;
}
