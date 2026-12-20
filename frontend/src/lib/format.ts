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

const oneDecimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 1 });
const monthDay = new Intl.DateTimeFormat("zh-CN", { month: "2-digit", day: "2-digit" });

/** 秒数渲染为可读时长：分钟（不足一小时）、小时（不足两天）、天；空值返回「暂无样本」。 */
export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return "暂无样本";
  const minutes = seconds / 60;
  if (minutes < 60) return `${Math.round(minutes)} 分钟`;
  if (minutes < 60 * 48) return `${oneDecimal.format(minutes / 60)} 小时`;
  return `${oneDecimal.format(minutes / 60 / 24)} 天`;
}

/** ISO 日期渲染为「MM-DD」（趋势轴标签）；无效输入原样返回。 */
export function formatMonthDay(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.valueOf())) return value;
  const parts = monthDay.formatToParts(date);
  const month = parts.find((part) => part.type === "month")?.value;
  const day = parts.find((part) => part.type === "day")?.value;
  return month && day ? `${month}-${day}` : value;
}
