import { api } from '../api/workspace.js';
import { empty, heading } from '../components/common/heading.js';
import { status } from '../components/common/status.js';
import { table } from '../components/common/table.js';
import { bindForm, notice } from '../hooks/forms.js';
import { escapeHtml as e, shortId, timeText } from '../utils/format.js';

function cameraForm(profile, camera) {
  const tolerance = camera?.tolerance || {};
  const fields = profile.error_columns.map(field => `<label>${e(field.label)}
    <input type="number" name="${field.key}" min="0" max="${field.max}" step="${field.step}"
      value="${tolerance[field.key] ?? 0}" required></label>`).join('');
  return `<form class="camera-form" data-camera="${e(camera?.code || '')}">
    <label>相机编号<input name="code" maxlength="40" value="${e(camera?.code || '')}" ${camera ? 'readonly' : ''} required></label>
    <label>相机名称<input name="name" maxlength="100" value="${e(camera?.name || '')}" required></label>
    ${fields}
    <div class="form-error" data-error role="alert"></div>
    <button type="submit">${camera ? '更新误差范围' : '登记相机'}</button>
  </form>`;
}

export async function calibrationsPage(profile, account, id) {
  const [cameras, calibrations] = await Promise.all([api.cameras(), api.calibrations()]);
  const activeCal = calibrations.find(item => item.active) || calibrations[0];
  const detail = id ? await api.calibration(id) : (activeCal && await api.calibration(activeCal.id));
  const canEdit = account.role === 'analyst';
  const selector = calibrations.map(item => `<a class="version ${detail?.id === item.id ? 'current' : ''}"
    href="#calibrations/${item.id}"><strong>v${item.version} 校准</strong>
    <span>${item.active ? '生效中 · ' : ''}${e(shortId(item.source_run_id))} · ${e(timeText(item.created_at))}</span></a>`).join('');
  const toleranceRows = cameras.map(camera => ({
    code: camera.code, name: camera.name,
    contrast: camera.tolerance.contrast, glare: camera.tolerance.glare,
    sharpness: camera.tolerance.sharpness, margin: camera.tolerance.margin,
  }));
  return {
    html: heading(profile.labels.calibrations, '登记各相机的测量误差范围，定稿生效的树；校准更新时先停用失效照片再放行同批仍可用的照片。') +
      `<div class="board"><aside class="side"><h2>相机误差范围</h2>
      ${cameras.length ? table([
        {key:'code',label:'编号'}, {key:'name',label:'名称'}, {key:'contrast',label:'对比度'},
        {key:'glare',label:'亮斑'}, {key:'sharpness',label:'锐度'}, {key:'margin',label:'边距'},
      ], toleranceRows) : '<p class="muted">尚未登记相机。</p>'}
      ${canEdit ? cameraForm(profile, null) : ''}
      <h2>校准版本</h2>${selector || '<p>尚无校准。</p>'}
      ${canEdit ? `<details class="intake"><summary>定稿新校准</summary>
        <form id="publish-form"><label>已完成计算单编号<input name="run_id" placeholder="粘贴计算单 UUID" minlength="36" maxlength="36" required></label>
        <p class="muted">将该计算单冻结的树与当前相机误差范围定稿为新生效校准，并重判全部已入册照片。</p>
        <div class="form-error" data-error role="alert"></div>
        <button type="submit">定稿并发</button></form></details>` : ''}
      <p class="muted">修改相机误差会改变历史判定；生效前请确认侦查班沿用该误差范围。</p>
      </aside>
      <section class="work">${detail ? `<div class="work-head"><div><h2>校准 v${detail.version}</h2>
        <p class="muted">来源计算单 <a href="#results/${detail.source_run_id}">${e(shortId(detail.source_run_id))}</a>
        · 树签名 <code>${e(detail.tree_signature)}</code> · ${e(timeText(detail.created_at))}</p></div>
        ${detail.active ? status('succeeded') : '<span class="muted">历史版本</span>'}</div>
        <h3>冻存的相机误差范围</h3>
        ${table([{key:'code',label:'编号'}, {key:'contrast',label:'对比度'}, {key:'glare',label:'亮斑'},
          {key:'sharpness',label:'锐度'}, {key:'margin',label:'边距'}],
          Object.entries(detail.tolerances).map(([code, tol]) => ({code, ...tol})))}` :
        empty('还没有生效的校准', '分析员登记相机误差后，把一次计算单的树定稿为校准。')}
      </section></div>`,
    mount(root, refresh) {
      if (canEdit) bindForm(root, 'publish-form', async data => {
        const published = await api.publishCalibration(data.get('run_id').trim());
        notice(`已定稿校准 v${published.version}，${published.readjudication.suspended} 张照片停用，${published.readjudication.released} 张仍可入册。`);
        refresh();
      });
      if (canEdit) for (const form of root.querySelectorAll('.camera-form')) {
        form.addEventListener('submit', async event => {
          event.preventDefault();
          const error = form.querySelector('[data-error]');
          if (error) error.textContent = '';
          const button = form.querySelector('button[type=submit]');
          button.disabled = true;
          try {
            const data = new FormData(form);
            const code = data.get('code').trim();
            const tolerance = Object.fromEntries(profile.error_columns.map(field => [field.key, Number(data.get(field.key))]));
            await api.saveCamera(code, { name: data.get('name').trim(), tolerance });
            notice('已保存相机误差范围。');
            refresh();
          } catch (problem) {
            if (error) error.textContent = problem.message;
            else notice(problem.message, 'error');
          } finally {
            button.disabled = false;
          }
        });
      }
    },
  };
}
