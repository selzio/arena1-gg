"""Add a match statistics panel without replacing the live tournament HTML."""
from argparse import ArgumentParser
from pathlib import Path
import os
import tempfile

def patch(data,rollback=False):
    start='/* ARENA1 server stats begin */'
    end='/* ARENA1 server stats end */'
    hook='grid.append(box);'
    call='const stats=matchStats(g);if(stats)box.append(stats);'
    if rollback:
        if start not in data:return data
        i=data.index(start);j=data.index(end,i)+len(end)+1
        return (data[:i]+data[j:]).replace(call+hook,hook,1)
    if start in data:return data
    render='const schedule=section(t.groups+'
    offset=data.index(render)
    helper=data.rfind('function ',0,offset)
    if helper<0 or data.count(hook)!=1 or data.count('list(g.results,"score")')!=1:
        raise ValueError('unexpected tournament template')
    label='''/* ARENA1 server stats begin */
function matchStats(group){
 const rows=Array.isArray(group.stats)?group.stats.slice(0,8):[];
 const ru=lang==="ru";
 const weaponNames={gauntlet:["Перчатка","Gauntlet"],machinegun:["Пулемёт","Machine Gun"],shotgun:["Дробовик","Shotgun"],grenade:["Гранатомёт","Grenade Launcher"],rocket:["Ракетница","Rocket Launcher"],lightning:["Шафт","Lightning Gun"],railgun:["Рейлган","Railgun"],plasma:["Плазмаган","Plasma Gun"],bfg:["BFG","BFG"],nailgun:["Гвоздемёт","Nailgun"],proxmine:["Миномёт","Prox Launcher"],chaingun:["Чейнган","Chaingun"],hmg:["HMG","HMG"]};
 const stats=el("details",undefined,"match-stats");
 stats.append(el("summary",ru?"Статистика с сервера":"Server match stats"));
 const list=el("ul",undefined,"match-stats-list");
 for(const player of rows){
   if(!player||typeof player.name!=="string"||!Number.isSafeInteger(player.frags)||!Number.isSafeInteger(player.kills)||!Number.isSafeInteger(player.deaths))continue;
   const row=el("li",undefined,"match-stats-player");
   row.append(el("strong",player.name),el("span",ru?("Счёт: "+player.frags+" · Убийства: "+player.kills+" · Смерти: "+player.deaths):("Score: "+player.frags+" · Kills: "+player.kills+" · Deaths: "+player.deaths),"muted"));
   const weapons=el("ul",undefined,"match-stats-weapons");
   for(const [key,names] of Object.entries(weaponNames)){
     const w=player.weapons?.[key];
     if(!w||!Number.isFinite(w.accuracy_pct)||w.accuracy_pct<0||w.accuracy_pct>100||!Number.isSafeInteger(w.shots)||w.shots<1||!Number.isSafeInteger(w.hits)||w.hits<0||w.hits>w.shots)continue;
     weapons.append(el("li",names[ru?0:1]+": "+new Intl.NumberFormat(lang,{maximumFractionDigits:1}).format(w.accuracy_pct)+"% ("+w.hits+"/"+w.shots+")","muted"));
   }
   if(weapons.children.length)row.append(weapons);
   list.append(row);
 }
 if(!list.children.length)return null;
 stats.append(list);return stats;
}
/* ARENA1 server stats end */
'''
    return (data[:helper]+label+data[helper:]).replace(hook,call+hook,1)

def main():
    p=ArgumentParser()
    p.add_argument("page",type=Path)
    p.add_argument("--rollback",action="store_true")
    a=p.parse_args()
    old=a.page.read_text()
    new=patch(old,a.rollback)
    if old==new:return
    fd,tmp=tempfile.mkstemp(prefix=".arena1-stats-",dir=a.page.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:f.write(new)
        os.chmod(tmp,0o644);os.replace(tmp,a.page)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

if __name__=="__main__":
    main()
