from evaluate410 import a,d,root
samples="""天体物理|The transit depth was 0.8%, not 8%. Because the host star is active, the radius estimate should be treated as an upper limit.|凌星深度为0.8%，而非8%。由于宿主恒星活动剧烈，半径估计值应视为上限。
海洋学|At 120°E, the internal tide propagated westward. The instrument measured velocity, not the displacement of the thermocline.|在东经120度，内潮向西传播。仪器测量的是流速，而非温跃层的位移。
医学统计|The risk ratio was 0.82 (95% CI 0.64–1.05). Although the point estimate was below 1, the interval included 1, so a benefit could not be established.|风险比为0.82（95%置信区间为0.64至1.05）。尽管点估计小于1，但区间包含1，因此无法确认存在获益。
计量经济|Prices rose by 4% in nominal terms but fell by 1% in real terms. The survey excluded households with no reported income.|名义价格上涨了4%，实际价格却下降了1%。该调查排除了未报告收入的家庭。
统计推断|Failure to reject the null hypothesis is not evidence of equivalence. The study was powered to detect a difference of 5 percentage points.|未能拒绝原假设并不能证明两者等效。该研究的统计功效足以检测出5个百分点的差异。
人工智能|Removing the attention layer reduced recall from 0.91 to 0.86. Precision remained unchanged, despite a smaller training set.|移除注意力层后，召回率从0.91降至0.86。尽管训练集缩小，精确率仍保持不变。
光学|The wavelength in vacuum was 532 nm. Doubling the slit width halved the angular width of the central maximum.|真空中的波长为532纳米。狭缝宽度加倍后，中央亮纹的角宽度减半。
环境科学|The concentration was below the detection limit of 0.2 mg/L. We did not substitute zero for missing values.|浓度低于0.2毫克/升的检出限。我们没有用零替代缺失值。
历史|The inscription was copied in 1420, nearly 200 years after the temple was built. The date refers to the copy, not the original.|铭文于1420年被抄录，距寺庙建成已有近200年。这一日期指抄本的年代，而非原件的年代。
法学|Unless the parties agree otherwise in writing, the license expires after 3 years. Silence does not constitute consent.|除非双方另有书面约定，否则许可在3年后到期。沉默不构成同意。
地球科学|The station was located 15 km southwest of the epicenter. The reported depth of 8 km is relative to sea level, not the ground surface.|测站位于震中西南方向15千米处。报告的8千米深度以海平面为基准，而非地表。
流体力学|When Re < 2,000, the flow was assumed to be laminar. This assumption need not hold near the inlet.|当 Re < 2,000 时，假定流动为层流。这一假设在入口附近未必成立。"""
if __name__=='__main__':
 path=d/'passages'
 path.mkdir(exist_ok=True)
 with a.local_inference(root,a.prepare_model(root.parent/'resources',path/'state.json'),path) as e, (path/'results.tsv').open('w',encoding='utf8') as f:
    for rev in (False,True):
        e.reverse=rev
        for line in samples.splitlines():
            name,en,zh=line.split('|')
            src,ref=(zh,en) if rev else (en,zh)
            print(name,src,ref,e.translate(src).replace('\n',' '),sep='\t',file=f,flush=True)
