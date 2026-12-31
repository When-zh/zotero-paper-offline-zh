from pathlib import Path
import sys,json,time
sys.path.insert(0,str(Path.cwd()))
import academic as a
root=Path(sys.executable).parent
d=Path('../qa410').resolve()
d.mkdir(exist_ok=True)
pairs="""天文|The planet orbits its host star every 12 days.|这颗行星每12天绕其宿主恒星运行一周。
海洋|The thermocline deepened by 15 m, while surface salinity remained unchanged.|温跃层加深了15米，表层盐度保持不变。
统计|The confidence interval includes zero, so the effect may be negligible.|置信区间包含零，因此该效应可能微不足道。
经济|Inflation fell from 5% to 3%, a drop of 2 percentage points.|通胀率从5%降至3%，下降了2个百分点。
医学|There is insufficient evidence to rule out an increased risk of bleeding.|尚无充分证据排除出血风险升高的可能性。
物理|The electric field is perpendicular to the magnetic field.|电场与磁场相互垂直。
材料|The tensile strength increased by 8%, but ductility decreased.|抗拉强度提高了8%，但延展性下降了。
生态|Species richness declined only in fragmented habitats.|只有破碎化生境中的物种丰富度下降了。
心理|Participants were randomly assigned to one of three groups.|参与者被随机分配到三个组中的一个。
计算机|The classifier reduced false positives without increasing false negatives.|该分类器减少了假阳性，且没有增加假阴性。
语言|The pronoun refers to the speaker rather than the listener.|该代词指说话者而非听者。
考古|The pottery predates the wall by at least 200 years.|这批陶器比城墙至少早200年。
数学|Continuity is necessary but not sufficient for differentiability.|连续是可微的必要非充分条件。
化学|The pH remained below 6.5 throughout the experiment.|整个实验期间，pH值始终低于6.5。
地质|The earthquake occurred at a depth of approximately 10 km.|此次地震的震源深度约为10千米。
教育|After adjustment for age, the difference was no longer significant.|校正年龄后，差异不再显著。
气象|Rainfall is unlikely to exceed 20 mm in the next 24 hours.|未来24小时内降雨量不太可能超过20毫米。
法学|The exception applies only if both parties consent.|该例外仅在双方均同意时适用。
工程|The sensor failed to detect vibrations below 10 Hz.|传感器未能检测到低于10赫兹的振动。
社会|A higher income does not necessarily imply greater life satisfaction.|更高的收入并不一定意味着更高的生活满意度。"""
if __name__=='__main__':
 with a.local_inference(root,a.prepare_model(root.parent/'resources',d/'state.json'),d) as e, (d/'samples.tsv').open('w',encoding='utf8') as f:
    for rev in (False,True):
        e.reverse=rev
        for line in pairs.splitlines():
            field,en,zh=line.split('|')
            src,ref=(zh,en) if rev else (en,zh)
            t=time.time()
            value=e.translate(src)
            print(field,src,ref,value,round(time.time()-t,2),sep='\t',file=f,flush=True)
