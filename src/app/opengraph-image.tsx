import {ImageResponse} from 'next/og';

export const alt = 'Nerva X — AI code impact analysis with source evidence';
export const size = {width: 1200, height: 630};
export const contentType = 'image/png';

export default function OpenGraphImage() {
  return new ImageResponse(
    <div style={{background: '#10141d', color: '#f4f7fb', display: 'flex', flexDirection: 'column', height: '100%', justifyContent: 'center', padding: '72px', width: '100%'}}>
      <div style={{color: '#77e3c2', display: 'flex', fontSize: 28, fontWeight: 700, letterSpacing: 2}}>NERVA X</div>
      <div style={{display: 'flex', fontSize: 76, fontWeight: 800, lineHeight: 1.05, marginTop: 28}}>Understand every<br/>code change.</div>
      <div style={{color: '#b4c0d0', display: 'flex', fontSize: 28, marginTop: 30}}>AI code impact analysis · dependencies · regression evidence</div>
    </div>,
    size,
  );
}
