import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { Engagement } from '../api';
import { timeLabel } from '../format';
import { Empty } from './Feedback';

export function EngagementChart({ points }: { points: Engagement[] }) {
  if (!points.length) return <Empty title="Waiting for an engagement window">The chart populates after baseline warm-up.</Empty>;
  return <div className="chart">
    <div className="legend"><span>Chat messages/s</span><span>Baseline</span><span>Spike threshold</span></div>
    <div className="chart-body" role="img" aria-label="Chat volume against the baseline and detection threshold over time">
      <ResponsiveContainer width="100%" height="100%" minWidth={1} minHeight={1}>
        <ComposedChart data={points} margin={{ top: 14, right: 15, bottom: 4, left: 0 }}>
          <defs><linearGradient id="chatGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#a889ff" stopOpacity={.45} />
            <stop offset="100%" stopColor="#a889ff" stopOpacity={.03} />
          </linearGradient></defs>
          <CartesianGrid stroke="#2d293a" vertical={false} />
          <XAxis dataKey="at" tickFormatter={timeLabel} minTickGap={52} stroke="#918aab" fontSize={11} />
          <YAxis stroke="#918aab" fontSize={11} width={40} tickMargin={7} allowDecimals={false} />
          <Tooltip labelFormatter={label => timeLabel(String(label))}
            contentStyle={{ background: '#191622', borderColor: '#403451', borderRadius: 10, color: '#f6f4ff' }}
            itemStyle={{ color: '#e4daf9' }} />
          <Area dataKey="currentRate" name="Chat messages/s" type="monotone" stroke="#b49aff"
            fill="url(#chatGradient)" strokeWidth={2} isAnimationActive={false} />
          <Line dataKey="baselineRate" name="Baseline" stroke="#6dd2bd" dot={false} isAnimationActive={false} />
          <Line dataKey="threshold" name="Spike threshold" stroke="#e5b579" strokeDasharray="5 5"
            dot={false} isAnimationActive={false} />
          {points.filter(point => point.highlightId).map(point =>
            <ReferenceLine key={point.highlightId} x={point.at} stroke="#eb9dff" strokeDasharray="3 3" />)}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  </div>;
}
