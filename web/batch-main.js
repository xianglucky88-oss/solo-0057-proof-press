import { planBatch, verifyBatch } from './batch-request.js';
import { loadSample, readEditor, readRunSteps } from './batch-editor.js';
import { renderReport, renderPlanSteps } from './batch-view.js';

const $ = id => document.getElementById(id);
const setStatus = text => { $('batch-status').textContent = text; };
let controller = null;

async function runPlan() {
    controller?.abort();
    controller = new AbortController();
    try {
        setStatus('正在搜索清洁次数最少的可行计划…');
        const document = readEditor();
        const report = await planBatch(document, controller.signal);
        renderReport($('batch-result'), report, 'plan');
        renderPlanSteps($('plan-summary'), report.plan ? { feasible: true, steps: report.plan } : report);
        setStatus(report.feasible
            ? `计划完成：最少清洁 ${report.cleanings} 次。`
            : '无可行计划：交付单约束下保护区无法全部合格。');
    } catch (error) {
        if (!controller.signal.aborted) setStatus(error.message);
    }
}

async function runVerify() {
    controller?.abort();
    controller = new AbortController();
    try {
        setStatus('正在按实印方向与清洁记录复验…');
        const payload = readRunSteps();
        const report = await verifyBatch(payload, controller.signal);
        renderReport($('batch-result'), report, 'verify');
        $('plan-summary').replaceChildren();
        setStatus(report.feasible
            ? '复验通过：每张保护区均在容差内。'
            : '复验发现超差：已标出印张及纸面落点。');
    } catch (error) {
        if (!controller.signal.aborted) setStatus(error.message);
    }
}

$('load-sample').onclick = async () => {
    try {
        await loadSample();
        setStatus('已载入示例交付单，可直接规划或编辑。');
    } catch (error) {
        setStatus(error.message);
    }
};
$('plan-button').onclick = runPlan;
$('verify-button').onclick = runVerify;
$('batch-json').oninput = () => setStatus('交付单已修改，重新规划或复验时生效。');
loadSample().then(() => setStatus('已载入示例交付单，可直接规划或编辑。')).catch(error => setStatus(error.message));
