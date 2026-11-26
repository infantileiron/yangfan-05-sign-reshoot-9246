import { api } from '../api/workspace.js';
import { resultChart } from '../components/chart.js';
import { empty, exportButton, heading } from '../components/common/heading.js';
import { status } from '../components/common/status.js';
import { table } from '../components/common/table.js';
import { notice } from '../hooks/forms.js';
import { escapeHtml as e, shortId, timeText } from '../utils/format.js';

const scheduleVerdict = (decision, row) => `<span class="status s-${decision === '可用' ? 'succeeded' : decision === '补拍' ? 'failed' : 'hold'}">
  ${e(decision)}</span>`;

export async function resultsPage(profile, account, id) {
  const runs = await api.runs();
  const chosen = id || runs[0]?.id;
  if (!chosen) return { html: heading(profile.labels.results, profile.algorithm) +
    empty('还没有计算结果', '创建计算单，等待后台完成计算。', '<a href="#runs">回计算页面</a>') };
  const run = await api.run(chosen);
  const selector = runs.map(item => `<option value="${item.id}" ${item.id === run.id ? 'selected' : ''}>
      ${e(item.label)} · ${e(shortId(item.id))}</option>`).join('');
  const actions = run.result ? exportButton('/runs/' + run.id + '/csv', 'analysis.csv', '导出计算结果') : '';
  const intro = heading(profile.labels.results, profile.labels.action, actions) +
    `<div class="result-pick"><label>计算单<select id="choose-result">${selector}</select></label>
    ${status(run.status)}<span class="muted">${e(timeText(run.created_at))}</span></div>`;
  const mount = root => {
    root.querySelector('#choose-result').onchange = event => { location.hash = '#results/' + event.target.value; };
  };
  if (!run.result) {
    return {
      html: intro + (run.status === 'failed' ?
        empty('计算失败', run.error, '<a href="#runs">调整输入后重试</a>') :
        `<div class="empty"><h2>等待后台计算</h2><p>页面会自动更新当前计算状态。</p></div>`),
      mount,
      poll: ['queued', 'running'].includes(run.status),
    };
  }
  const result = run.result;
  const preview = run.interval_preview;
  const previewHtml = preview?.rows?.length ? `
    <h3>误差范围判定</h3>
    <p class="muted">按${e(preview.source)}检查每张照片误差范围内可能落到的叶子：全部可用才可自动放行，有分歧交编辑复测。</p>
    ${table(profile.interval_columns, preview.rows, (row, column, value) => {
      if (column.key === 'decision') return scheduleVerdict(value, row);
      if (column.key === 'leaves') return e(String(value));
      return e(value);
    })}` : '';
  const approved = run.review?.decision === 'approve' ? run.review.samples : [];
  const releaseForm = approved.length && account.role === 'reviewer' ? `
    <h3>放行入册</h3>
    <form id="release-form">
      <p>下列照片已由复核员签发。误差范围内全部叶子判可用的会自动入册，其余退回补拍或交编辑复测。</p>
      ${table(profile.result_columns, result.rows.filter(row => approved.includes(row.sample_id)), undefined, true)}
      <div class="form-error" data-error role="alert"></div>
      <button type="submit">按误差范围放行</button>
    </form>` : '';
  return {
    html: intro + `<div class="board results-board"><aside class="side">
      <h2>本次口径</h2><dl class="meta"><dt>${e(profile.parameter.label)}</dt><dd>${e(run.parameter)}</dd>
      <dt>数据版本</dt><dd><a href="#datasets/${run.dataset_id}">${shortId(run.dataset_id)}</a></dd>
      </dl><p class="muted">${e(profile.downstream)}</p>
      <a class="button" href="#handoff/${run.id}">查看签审</a>
      <a class="button quiet" href="#registrations">入册台账</a>
      </aside><section class="work">
      <h2>${e(result.summary)}</h2>
      <dl class="metrics">${result.metrics.map(metric => `<div><dt>${e(metric.label)}</dt><dd>${e(metric.value)}</dd></div>`).join('')}</dl>
      ${resultChart(result.rows, profile.chart)}
      ${previewHtml}
      <h3>${e(profile.labels.action)}</h3>
      ${table(profile.result_columns, result.rows)}
      ${releaseForm}
      <details class="details"><summary>计算说明</summary><ul>${result.notes.map(note => '<li>' + e(note) + '</li>').join('')}</ul></details>
      </section></div>`,
    mount(root, refresh) {
      root.querySelector('#choose-result').onchange = event => { location.hash = '#results/' + event.target.value; };
      const form = root.querySelector('#release-form');
      if (!form) return;
      form.addEventListener('submit', async event => {
        event.preventDefault();
        const error = form.querySelector('[data-error]');
        if (error) error.textContent = '';
        const button = form.querySelector('button[type=submit]');
        button.disabled = true;
        try {
          const samples = [...form.querySelectorAll('input[name=samples]:checked')].map(box => box.value);
          if (!samples.length) throw new Error('请至少勾选一张要放行的照片。');
          const outcome = await api.release(run.id, samples);
          const rejected = outcome.samples.filter(item => !item.released);
          notice(`已入册 ${outcome.released} 张。` + (rejected.length ?
            `未放行：${rejected.map(item => item.sample_id + '（' + item.decision + '）').join('、')}。` : ''));
          location.hash = '#registrations';
        } catch (problem) {
          if (error) error.textContent = problem.message;
        } finally {
          button.disabled = false;
        }
      });
    },
  };
}
