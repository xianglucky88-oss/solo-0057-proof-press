import { download } from './download.js';

const $ = id => document.getElementById(id);
const VIEW_LABELS = {
    clean: '干净校样（阅读方向）',
    actual: '实印合成（含蹭墨，阅读方向）',
    marked: '超标落点标注',
    C: 'C 版灰图', M: 'M 版灰图', Y: 'Y 版灰图', K: 'K 版灰图',
};

function badge(card) {
    if (card.ok) return '<span class="ok">合格</span>';
    return `<span class="bad">超差 ×${card.violations.length}</span>`;
}

function cardBlock(card, index) {
    const views = Object.keys(card.images);
    const options = views.map(view => `<option value="${view}">${VIEW_LABELS[view] ?? view}</option>`).join('');
    const violations = card.violations.map(v =>
        `<li>(${v.x}, ${v.y}) 色差 RGB ${v.deltas.join(' / ')} ｜ 干净 ${v.clean.join(',')} → 实印 ${v.actual.join(',')}</li>`).join('');
    return `<article class="card" data-index="${index}">
      <header><h3>${index + 1}. ${card.name} ${badge(card)}</h3>
        <p>装纸方向：<strong>${card.orientation_label}</strong>${card.clean_before ? ' ｜ 本张前清洁滚轮' : ''}</p>
        <p>纸基 ${card.paper} ｜ 容差 ±${card.tolerance} 灰度级 ｜ 保护区 ${card.regions.map(r => `[${r.join(',')}]`).join(' ') || '无'}</p>
      </header>
      <div class="card-body">
        <img class="card-img" alt="${card.name} ${VIEW_LABELS[views[0]]}" src="data:image/png;base64,${card.images[views[0]]}">
        <div>
          <label>查看 <select class="view">${options}</select></label>
          <button class="save-img" type="button">下载当前图 PNG</button>
          <button class="save-zip" type="button">下载本张图包 ZIP</button>
          ${violations ? `<ul class="violations">${violations}</ul>` : '<p class="muted">保护区全部合格。</p>'}
        </div>
      </div>
    </article>`;
}

export function renderReport(target, report, mode) {
    if (!report.feasible && mode === 'plan') {
        target.innerHTML = `<div class="infeasible"><h2>无可行上机计划</h2><p>${report.reason}</p>
          <p>交付单给定的方向与可清洁空档下，没有任何安排能让全部保护区合格。</p></div>`;
        return;
    }
    const head = mode === 'plan'
        ? `<h2>上机计划${report.feasible ? '' : '（复验）'}</h2>
           <p>清洁次数：<strong>${report.cleanings}</strong>${report.cleaning_gaps.length ? ` ｜ 清洁空档：${report.cleaning_gaps.map(g => `第 ${g + 1}–${g + 2} 张之间`).join('；')}` : ' ｜ 全程无需清洁'}</p>`
        : `<h2>实印复验结果</h2>
           <p class="${report.feasible ? 'ok' : 'bad'}">${report.feasible ? '全部保护区合格' : '存在超差，已在下方标注印张与纸面落点'} ｜ 清洁 ${report.cleanings} 次</p>`;
    target.innerHTML = head + report.cards.map(cardBlock).join('');
    target.querySelectorAll('.card').forEach((block, index) => {
        const card = report.cards[index];
        const img = block.querySelector('.card-img');
        const select = block.querySelector('.view');
        select.onchange = () => {
            const view = select.value;
            img.src = `data:image/png;base64,${card.images[view]}`;
            img.alt = `${card.name} ${VIEW_LABELS[view] ?? view}`;
        };
        block.querySelector('.save-img').onclick = () =>
            download(card.images[select.value], 'image/png', `card-${index + 1}-${select.value}.png`);
        block.querySelector('.save-zip').onclick = () =>
            download(card.zip, 'application/zip', `card-${index + 1}-bundle.zip`);
    });
}

export function renderPlanSteps(target, plan) {
    if (!plan.feasible) {
        target.replaceChildren();
        return;
    }
    target.replaceChildren(...plan.steps.map((step, index) => {
        const row = document.createElement('p');
        row.textContent = `第 ${index + 1} 张：${step.orientation === 'normal' ? '正向' : '转半圈'}`
            + (step.clean_before ? ` ｜ 在空档 ${step.gap + 1} 清洁` : '');
        return row;
    }));
}
