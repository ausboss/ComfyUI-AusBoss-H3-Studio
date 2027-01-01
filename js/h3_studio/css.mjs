// The studio panel's layout. Colours, corners and text sizes come from the
// pack's palette; buttons and number boxes are the shared ones.
import { FONT_UI, RADIUS_CARD, RADIUS_CONTROL, RADIUS_XS, SELECT_CHEVRON, THEME as T } from "../shared/theme.mjs";

export function ensureStudioCss() {
  if (document.getElementById("ausboss-h3s-css")) return;
  const style = document.createElement("style");
  style.id = "ausboss-h3s-css";
  style.textContent = `
.ausboss-h3s{box-sizing:border-box;width:100%;height:100%;container-type:inline-size;display:flex;flex-direction:column;gap:8px;padding:8px;border-radius:${RADIUS_CARD}px;background:${T.card};color:${T.inkSoft};font:12px/1.35 ${FONT_UI};overflow:hidden;position:relative}
.ausboss-h3s *{box-sizing:border-box}
.ausboss-h3s-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap;flex:none}
.ausboss-h3s-push{margin-left:auto}
.ausboss-h3s .ausboss-panel-switch{align-self:center}
.ausboss-h3s-group{display:inline-flex;align-items:center;gap:4px;margin-left:auto}
.ausboss-h3s-pills{display:inline-flex;height:26px;padding:2px;border-radius:${RADIUS_CONTROL}px;background:${T.fill}}
.ausboss-h3s-pills button{border:0;padding:0 10px;border-radius:${RADIUS_XS}px;background:transparent;color:${T.label};font:600 11px/1 ${FONT_UI};cursor:pointer;white-space:nowrap}
.ausboss-h3s-pills button:hover{color:${T.inkHover}}
.ausboss-h3s-pills button[aria-pressed=true]{background:${T.brand};color:${T.onBrand}}
.ausboss-h3s-body{flex:1 1 0;min-height:0;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px}
.ausboss-h3s-col{display:flex;flex-direction:column;gap:8px;min-width:0;min-height:0}
.ausboss-h3s-cap{display:flex;align-items:center;gap:8px;flex:none;color:${T.faint};font:600 10px/1 ${FONT_UI};letter-spacing:.1em;text-transform:uppercase}
.ausboss-h3s-cap::after{content:"";flex:1;height:1px;background:${T.rule};order:1}
.ausboss-h3s-cap>.ausboss-compact-action{order:2;text-transform:none;letter-spacing:0}
.ausboss-h3s-stage{position:relative;flex:1000 1 0;min-height:150px;max-height:calc((50cqw - 14px) / var(--h3s-shape,1.75));border-radius:${RADIUS_CONTROL}px;background:#000;overflow:hidden}
.ausboss-h3s-stage video,.ausboss-h3s-stage img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}
.ausboss-h3s-stage:has(>.ausboss-h3s-empty:not([hidden])){background:${T.well};box-shadow:inset 0 0 0 1px ${T.rule}}
.ausboss-h3s-empty{position:absolute;inset:0;display:grid;place-items:center;padding:20px;text-align:center;color:${T.label};white-space:pre-line}
.ausboss-h3s-badge{position:absolute;left:8px;top:8px;padding:4px 7px;border-radius:${RADIUS_XS}px;background:rgba(0,0,0,.66);color:${T.ink};font:600 11px/1 ${FONT_UI};pointer-events:none}
.ausboss-h3s-stage>.ausboss-h3s-pills{position:absolute;right:8px;top:8px;background:rgba(0,0,0,.66)}
.ausboss-h3s-pills[hidden]{display:none}
.ausboss-h3s-strip{position:relative;flex:none;height:46px;display:flex;gap:2px;user-select:none}
.ausboss-h3s-seg{position:relative;min-width:0;flex:1 1 0;border-radius:${RADIUS_XS}px;background:${T.fill} center/cover no-repeat;cursor:pointer;overflow:hidden;color:${T.ink}}
.ausboss-h3s-seg::before{content:"";position:absolute;inset:0;background:linear-gradient(transparent 30%,rgba(0,0,0,.72))}
.ausboss-h3s-seg span{position:absolute;left:6px;bottom:7px;font:600 10px/1 ${FONT_UI};white-space:nowrap}
.ausboss-h3s-seg i{position:absolute;left:0;bottom:0;height:3px;width:100%;background:${T.switchOff}}
.ausboss-h3s-seg.ready i{background:${T.brand}}
.ausboss-h3s-seg.making i{background:${T.warn}}
.ausboss-h3s-seg.on{outline:2px solid ${T.brand};outline-offset:-2px}
.ausboss-h3s-grip{position:absolute;top:0;bottom:0;width:10px;margin-left:-6px;cursor:ew-resize;z-index:2;touch-action:none}
.ausboss-h3s-grip:hover::after{content:"";position:absolute;left:4px;top:4px;bottom:4px;width:2px;border-radius:2px;background:${T.inkHover}}
.ausboss-h3s-head{position:absolute;top:-3px;bottom:-3px;width:2px;margin-left:-1px;background:${T.inkHover};pointer-events:none;z-index:3}
.ausboss-h3s textarea,.ausboss-h3s-field{width:100%;border:1px solid transparent;border-radius:${RADIUS_CONTROL}px;background:${T.fill};color:${T.ink};font:12px/1.4 ${FONT_UI};padding:6px 8px;resize:none;outline:none}
.ausboss-h3s-field{height:26px;padding:0 8px}
.ausboss-h3s-heard{display:flex;align-items:center;flex:1 1 160px;min-width:0;padding-left:8px;border-radius:${RADIUS_CONTROL}px;background:${T.fill};color:${T.label};font:600 11px/1 ${FONT_UI}}
.ausboss-h3s-heard .ausboss-h3s-field{flex:1;width:0;background:transparent}
.ausboss-h3s textarea::placeholder,.ausboss-h3s-field::placeholder{color:${T.faint}}
.ausboss-h3s textarea:focus,.ausboss-h3s-field:focus,.ausboss-h3s select:focus-visible{outline:2px solid ${T.brand};outline-offset:-1px}
.ausboss-h3s select{height:24px;border:1px solid transparent;border-radius:${RADIUS_CONTROL}px;background:${T.fill} ${SELECT_CHEVRON} no-repeat right 7px center;color:${T.ink};font:600 11px/1 ${FONT_UI};padding:0 20px 0 7px;appearance:none;cursor:pointer;outline:none;min-width:0}
.ausboss-h3s select:hover{background-color:${T.fillHover}}
.ausboss-h3s select option{background:${T.fill};color:${T.ink}}
.ausboss-h3s-tiles{display:flex;gap:8px;flex-wrap:wrap;flex:none}
.ausboss-h3s-added{display:flex;align-items:center;gap:8px;flex:none;color:${T.label};font-size:11px}
.ausboss-h3s-added[hidden]{display:none}
.ausboss-h3s-added>span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ausboss-h3s-added>.ausboss-compact-action{flex:none}
.ausboss-h3s-tile{position:relative;width:75px;display:flex;flex-direction:column;gap:4px}
.ausboss-h3s-tile select{width:100%}
.ausboss-h3s-face{position:relative;height:66px;border:0;padding:0;border-radius:${RADIUS_CONTROL}px;background:${T.fill};color:${T.label};overflow:hidden;cursor:pointer;font:600 11px/1.25 ${FONT_UI};display:grid;place-items:center;text-align:center}
.ausboss-h3s-face:hover{background:${T.fillHover};color:${T.inkHover}}
.ausboss-h3s-face img,.ausboss-h3s-face canvas,.ausboss-h3s-face video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:50% 12%}
.ausboss-h3s-face b{padding:0 6px;font-weight:600;overflow-wrap:anywhere}
.ausboss-h3s-at{position:absolute;left:4px;top:4px;border:0;padding:3px 5px;border-radius:${RADIUS_XS}px;background:${T.brand};color:${T.onBrand};font:700 11px/1 ${FONT_UI};cursor:pointer}
.ausboss-h3s-x{position:absolute;right:4px;top:4px;width:18px;height:18px;border:0;padding:0;border-radius:${RADIUS_XS}px;background:rgba(0,0,0,.66);color:${T.ink};font:600 12px/1 ${FONT_UI};cursor:pointer;opacity:.75}
.ausboss-h3s-x:hover{opacity:1;background:${T.dangerSoft};color:${T.dangerInk}}
.ausboss-h3s.dropping::after{content:"Drop it here";position:absolute;inset:4px;display:grid;place-items:center;border-radius:${RADIUS_CARD}px;outline:2px dashed ${T.brand};background:rgba(8,20,19,.8);color:${T.brandInk};font:600 16px/1 ${FONT_UI};z-index:9;pointer-events:none}
.ausboss-h3s-set{display:inline-flex;align-items:center;gap:6px;color:${T.label};font-size:11px}
.ausboss-h3s-set>.ausboss-scrub{height:24px}
.ausboss-h3s-song{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
/* What is left under the player goes to the words, so the panel has no empty corner. */
.ausboss-h3s-words{flex:1 0 118px;min-height:0;display:flex;gap:12px}
.ausboss-h3s-words>.ausboss-h3s-col{flex:1 1 0}
.ausboss-h3s-words textarea{flex:1 1 0;min-height:44px;scrollbar-width:thin;scrollbar-color:${T.fillHover} transparent}
.ausboss-h3s-words .ausboss-h3s-note{margin:0;flex:none}
.ausboss-h3s-cap>select{order:2;height:20px}
.ausboss-h3s-tap{flex:1 1 0;min-height:0;display:flex;flex-direction:column;gap:6px}
.ausboss-h3s-tap audio{flex:none;width:100%;height:28px}
.ausboss-h3s-tap .ausboss-h3s-go{height:26px;flex:1}
.ausboss-h3s-lines{flex:1 1 0;min-height:0;overflow-y:auto;position:relative;display:flex;flex-direction:column;scrollbar-width:thin;scrollbar-color:${T.fillHover} transparent}
.ausboss-h3s-lines button{flex:none;display:flex;gap:8px;border:0;padding:4px 6px;border-radius:${RADIUS_XS}px;background:transparent;color:${T.inkSoft};font:12px/1.3 ${FONT_UI};text-align:left;cursor:pointer}
.ausboss-h3s-lines button:hover{background:${T.fill}}
.ausboss-h3s-lines button.on{background:${T.brandSoft};color:${T.brandInk};font-weight:600}
.ausboss-h3s-lines span{width:40px;flex:none;color:${T.label};font-variant-numeric:tabular-nums}
.ausboss-h3s.tapping .ausboss-h3s-stage~:not(.ausboss-h3s-words,.ausboss-h3s-strip),.ausboss-h3s.tapping .ausboss-h3s-words>:first-child{display:none}
.ausboss-h3s-sung{margin-top:4px;color:${T.brandInk};font-size:11px}
.ausboss-h3s-sung:empty{display:none}
.ausboss-h3s-list{flex:1 1 0;min-height:0;overflow-y:auto;display:flex;flex-direction:column;gap:6px;padding-right:4px;scrollbar-width:thin;scrollbar-color:${T.fillHover} transparent}
.ausboss-h3s-part{display:grid;grid-template-columns:84px minmax(0,1fr);gap:8px;padding:6px;border-radius:${RADIUS_CONTROL}px;background:rgba(255,255,255,.035);flex:none;border-left:3px solid ${T.switchOff}}
.ausboss-h3s-part.ready{border-left-color:${T.brand}}
.ausboss-h3s-part.making{border-left-color:${T.warn}}
.ausboss-h3s-part.on{background:rgba(255,255,255,.075)}
.ausboss-h3s-under{display:flex;gap:6px}
.ausboss-h3s-hears.seed{flex:none;padding-left:0}
.ausboss-h3s-hears.seed .ausboss-h3s-field{flex:none;width:92px}
.ausboss-h3s-hears{flex:1;min-width:0;display:flex;align-items:center;margin-top:3px;padding-left:8px;color:${T.label};font:600 11px/1 ${FONT_UI}}
.ausboss-h3s-hears .ausboss-h3s-field{flex:1;width:0;height:22px;background:transparent;font-size:11px}
.ausboss-h3s-under>.ausboss-compact-action{align-self:center;margin:3px 0 0 auto;flex:none}
.ausboss-h3s-part.own .ausboss-h3s-tools+textarea,.ausboss-h3s-part.own .ausboss-h3s-hears:not(.seed){opacity:.45}
.ausboss-h3s-raw{margin-top:5px}
.ausboss-h3s-raw .ausboss-h3s-row{align-items:flex-start;flex-wrap:nowrap}
.ausboss-h3s-raw .ausboss-h3s-note{flex:1;min-width:0}
.ausboss-h3s-raw .ausboss-compact-action{margin-top:4px;flex:none}
.ausboss-h3s-part textarea{background:${T.card};min-height:42px;max-height:112px;field-sizing:content}
.ausboss-h3s-raw textarea{min-height:120px;max-height:320px;font-size:11px}
.ausboss-h3s-thumb{position:relative;height:100%;min-height:62px;border:0;padding:0;border-radius:${RADIUS_XS}px;background:${T.well} center/cover no-repeat;color:${T.ink};cursor:pointer;overflow:hidden}
.ausboss-h3s-thumb b{position:absolute;left:4px;top:4px;padding:3px 5px;border-radius:${RADIUS_XS}px;background:rgba(0,0,0,.66);font:700 10px/1 ${FONT_UI}}
.ausboss-h3s-thumb.blank{background:${T.fill}}
.ausboss-h3s-thumb.blank b{inset:0;display:grid;place-items:center;background:none;color:${T.faint};font-size:20px}
.ausboss-h3s-tools{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:5px;min-height:24px}
.ausboss-h3s-time{color:${T.ink};font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap}
.ausboss-h3s-tools .ausboss-scrub{height:24px}
.ausboss-h3s-takes{display:inline-flex;align-items:center;gap:2px;color:${T.label};font:600 11px/1 ${FONT_UI}}
.ausboss-h3s-takes .ausboss-compact-action{padding:0 5px;min-width:20px}
.ausboss-h3s-note{margin-top:4px;color:${T.label};font-size:11px}
.ausboss-h3s-note:empty{display:none}
.ausboss-h3s-note.warn{color:${T.warnInk}}
.ausboss-h3s-foot{display:flex;flex-wrap:wrap;justify-content:flex-end;align-items:center;gap:8px;flex:none;min-height:30px}
.ausboss-h3s-says{flex:1 1 170px;min-width:0;color:${T.label};overflow:hidden;text-overflow:ellipsis;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.ausboss-h3s-says.bad{color:${T.dangerInk}}
.ausboss-h3s-go{height:30px;padding:0 16px;border:0;border-radius:${RADIUS_CONTROL}px;background:${T.brand};color:${T.onBrand};font:700 12px/1 ${FONT_UI};cursor:pointer;white-space:nowrap;flex:none}
.ausboss-h3s-go:hover{filter:brightness(1.1)}
.ausboss-h3s-go.stop{background:${T.dangerSoft};color:${T.dangerInk}}
.ausboss-h3s-go:disabled{background:${T.brandSoft};color:${T.brandInk};cursor:default;filter:none}
.ausboss-h3s-go:focus-visible{outline:2px solid ${T.inkHover};outline-offset:1px}
.ausboss-h3s-draft{display:flex;flex-direction:column;gap:6px;padding:8px;border-radius:${RADIUS_CONTROL}px;background:${T.brandSoft};color:${T.ink};flex:none;max-height:60%;overflow-y:auto}
.ausboss-h3s-draft ol{margin:0;padding-left:20px}
.ausboss-h3s-draft li{margin:2px 0}
.ausboss-h3s-more{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:6px 14px;padding:8px;border-radius:${RADIUS_CONTROL}px;background:rgba(255,255,255,.035);flex:none}
.ausboss-h3s-more label{display:flex;align-items:center;gap:8px;color:${T.label};font-size:11px}
.ausboss-h3s-more label>:last-child{flex:1;min-width:0;margin-left:0}
.ausboss-h3s-more label>span{width:74px;flex:none}
.ausboss-h3s [hidden]{display:none!important}
/* Nodes 2.0 adds its own copy of each step's picture under the widgets, with its size. The stage shows it already. */
[data-testid^="node-body-"]:has(>* .ausboss-h3s)>img,[data-testid^="node-body-"]:has(>* .ausboss-h3s)>img+div{display:none!important}
@container (max-width:719px){
  .ausboss-h3s-body{display:flex;flex-direction:column;overflow:hidden auto;scrollbar-width:thin;scrollbar-color:${T.fillHover} transparent}
  .ausboss-h3s-col{flex:none}
  .ausboss-h3s-stage{flex:none;height:220px;max-height:none}
  .ausboss-h3s-list{flex:none;overflow:visible}
  .ausboss-h3s-words{flex:none;flex-wrap:wrap}
  .ausboss-h3s-words>.ausboss-h3s-col{flex:1 1 300px;min-height:150px}
  .ausboss-h3s-tap{min-height:220px}
}
`;
  document.head.append(style);
}
