// Styles injected into #officeStage by company.js (labels, bubbles, tooltips).
export const officeStyles = `
    #officeStage{position:relative;overflow:hidden;isolation:isolate;touch-action:none;min-height:360px}
    #officeStage>canvas{display:block;width:100%;height:100%;outline:none;image-rendering:pixelated}
    .office-label-layer{position:absolute;inset:0;pointer-events:none;overflow:hidden;z-index:2}
    .office-person-label{position:absolute;display:inline-flex;align-items:center;justify-content:center;gap:5px;box-sizing:border-box;width:82px;min-width:82px;max-width:82px;height:25px;padding:4px 7px;border:2px solid #3b5566;border-radius:3px;background:#0d1822ee;color:#f0f8f4;font:600 11px/1.2 'Cascadia Mono',ui-monospace,Consolas,system-ui,sans-serif;white-space:nowrap;box-shadow:0 3px 0 #05090d,0 6px 12px #0006;transform:translate(-50%,-100%);transition:background .15s,border-color .15s;pointer-events:auto;cursor:pointer}
    .office-person-label strong{display:block;overflow:hidden;text-overflow:ellipsis;max-width:83px;font-weight:500}.office-person-label::before{content:"";width:6px;height:6px;border-radius:0;background:#aabed0;flex:none}.office-person-label[data-status="working"]::before{background:#4dffc4;box-shadow:0 0 6px #4dffc4}.office-person-label[data-status="completed"]::before{background:#e4c87c}.office-person-label[data-status="stopped"]::before{background:#8a9b9e}.office-person-label[data-status="error"]::before{background:#f09590}
    .office-person-label small{display:none}
    .office-task-tooltip{position:fixed;z-index:100;box-sizing:border-box;width:230px;max-width:calc(100vw - 16px);padding:10px 12px;border:2px solid #3f6a75;border-radius:4px;background:#0c1820f5;color:#d8e9e8;font:13px/1.55 system-ui,sans-serif;box-shadow:0 8px 24px #0004;pointer-events:none;transform:translateX(-50%);overflow:hidden}
    .office-task-tooltip[hidden]{display:none}.office-task-tooltip strong{display:block;font-size:13px;margin-bottom:4px;color:#abdfca}.office-task-tooltip p{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}
    .office-sleep-label{position:absolute;transform:translate(-50%,-100%);padding:3px 11px 4px;border:2px solid #8fc4ff;border-radius:999px;background:#12263ee6;color:#e4f2ff;font:800 20px/1.1 ui-monospace,'Cascadia Mono',Consolas,monospace;font-style:italic;letter-spacing:3px;text-shadow:0 0 8px #6fb6ff,0 0 16px #4a90ff;box-shadow:0 0 14px #4a90ff88,0 3px 0 #08111c;pointer-events:none;white-space:nowrap;animation:sleepBob 2.2s ease-in-out infinite}
     .office-sleep-label::after{content:"";position:absolute;left:50%;bottom:-9px;width:8px;height:8px;margin-left:-4px;border:2px solid #8fc4ff;border-radius:50%;background:#12263e}
     @keyframes sleepBob{0%,100%{margin-top:0;opacity:.82;filter:brightness(1)}50%{margin-top:-8px;opacity:1;filter:brightness(1.25)}}
     @media(prefers-reduced-motion:reduce){.office-sleep-label{animation:none}}
    .office-sleep-label[hidden]{display:none}
    .office-wait-label,.office-alert-label{position:absolute;box-sizing:border-box;transform:translate(-50%,-100%);pointer-events:none;border-radius:999px;background-color:#12263e;animation:sleepBob 2.2s ease-in-out infinite}
    .office-wait-label::after,.office-alert-label::after{content:"";position:absolute;left:50%;bottom:-9px;width:8px;height:8px;margin-left:-4px;border-radius:50%;background:#12263e}
    .office-wait-label{width:30px;height:30px;border:2px solid #ffd27a;box-shadow:0 0 14px #ffc85a88,0 3px 0 #08111c;background-image:linear-gradient(#ffdc8f,#ffdc8f),linear-gradient(#ffdc8f,#ffdc8f);background-repeat:no-repeat;background-size:2px 10px,8px 2px;background-position:12px 4px,12px 12px}
    .office-wait-label::after{border:2px solid #ffd27a}
    .office-alert-label{min-width:30px;height:30px;padding:0 9px;border:2px solid #ff8b7d;color:#ffe4df;text-align:center;font:900 20px/26px ui-monospace,'Cascadia Mono',Consolas,monospace;text-shadow:0 0 8px #ff6b5f,0 0 16px #ff4a3a;box-shadow:0 0 14px #ff5a4a99,0 3px 0 #08111c}
    .office-alert-label::after{border:2px solid #ff8b7d}
    .office-wait-label[hidden],.office-alert-label[hidden]{display:none}
    @media(prefers-reduced-motion:reduce){.office-wait-label,.office-alert-label{animation:none}}
    .office-person-label[data-busy="true"]{border-color:#4dffc4;box-shadow:0 0 12px #4dffc466,0 3px 0 #05090d;animation:busyGlow 2s ease-in-out infinite}
    .office-person-label[data-lifecycle="arriving"]{box-shadow:0 0 12px #83d9b866,0 3px 0 #05090d}.office-person-label[data-lifecycle="leaving"]{box-shadow:0 0 12px #d7b77f66,0 3px 0 #05090d}
    @keyframes busyGlow{0%,100%{box-shadow:0 0 6px #4dffc433,0 3px 0 #05090d}50%{box-shadow:0 0 16px #4dffc499,0 3px 0 #05090d}}
    @media(prefers-reduced-motion:reduce){.office-person-label[data-busy="true"]{animation:none}}
    .office-person-label.selected{border-color:#ffd666;background:#2f3a24f5;box-shadow:0 3px 0 #05090d,0 0 14px #ffd66655}
    .office-person-label[data-lifecycle="arriving"]{border-color:#83d9b8;background:#20443d}.office-person-label[data-lifecycle="leaving"]{border-color:#d7b77f;background:#403a2d}
    .office-person-label.hovered{border-color:#91d9d0;z-index:5}
    .office-person-label[data-status="error"] small{color:#ffaaa1}
    .office-person-label[data-status="working"] small{color:#8de0c6}
    .office-person-label[data-status="completed"] small{color:#e9d087}
    .office-empty{position:absolute;left:50%;bottom:14px;transform:translateX(-50%);max-width:90%;padding:8px 14px;border:1px solid #73949d33;border-radius:9px;background:#152830e6;color:#b9cfce;font:12px/1.6 system-ui;text-align:center;pointer-events:none;z-index:3}
`;
