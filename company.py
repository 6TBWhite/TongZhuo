"""Table-local agreements. Only an addressed chat reply may change them."""
LABEL={"normal":"照常打","playful":"轻松打","serious":"认真打","gentle":"少施压"}
MODES=list(LABEL)


class Agreement:
    def __init__(self):
        self.table="normal"
        self.once={}
        self.hint=None

    def start(self,num):
        self.once={n:mode for n,mode in self.once.items() if n>=num}
        if self.hint and self.hint[0]<num:
            self.hint=None

    def update(self,change,anchor,current,settled):
        """The send-time anchor, not completion time, defines this/next hand."""
        if not isinstance(change,dict):
            return False
        before=self.view(current)
        n=anchor["hand"]
        first=current+int(bool(settled))
        table=change.get("table")
        if table in MODES:
            self.table=table
            self.once.clear()
            self.hint=None
        for target,scope in ((n,"hand"),(n+1,"next")):
            value=change.get(scope)
            if value in MODES and target>=first:
                self.once[target]=value
                if self.hint and self.hint[0]==target:
                    self.hint=None
        # An explicit short-lived request can shade two moves at most.
        guess=change.get("hint")
        at=n+int(anchor["street"]=="结算后")
        if (guess in MODES and guess!="normal" and self.table=="normal" and at not in self.once
                and not any(change.get(k) in MODES for k in ("table","hand","next")) and at>=first):
            self.hint=(at,guess,2)
        return self.view(current)!=before

    def played(self,num):
        if self.hint and self.hint[0]==num:
            n,mode,left=self.hint
            self.hint=(n,mode,left-1) if left>1 else None

    def view(self,num):
        if num in self.once:
            mode,scope=self.once[num],"hand"
        elif self.hint and self.hint[0]==num:
            mode,scope=self.hint[1],"hint"
        else:
            mode,scope=self.table,"table"
        data=dict(mode=mode,scope=scope,table=self.table)
        if num+1 in self.once:
            data["next"]=self.once[num+1]
        if self.hint and self.hint[0]==num:
            data["left"]=self.hint[2]
        return data

    def label(self,num):
        # Expose the current agreement, including any short-lived request.
        labels=[]
        if self.table!="normal":
            labels.append("这桌"+LABEL[self.table])
        for i,prefix in ((num,"这手"),(num+1,"下一手")):
            if i in self.once:
                labels.append(prefix+LABEL[self.once[i]])
        if self.hint and self.hint[0]==num:
            labels.append(f"接下来 {self.hint[2]} 步"+LABEL[self.hint[1]])
        return " · ".join(labels)
