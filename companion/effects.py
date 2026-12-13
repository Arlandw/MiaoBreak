"""Key PWM model in physical position order, corresponding to effects.h."""
POSITIONS = ((0,1,2,3,4,5,40,49, 12,13,14,15,16,17,48,45, 24,25,26,27,28,29,44,41,36,37),
             (11,10,9,8,7,6,43,50, 23,22,21,20,19,18,51,46, 35,34,33,32,31,30,47,42,39,38))
PEAK = ((0,4,8,12,16,20,20,32, 0,4,8,12,16,20,27,29, 0,4,8,12,16,20,24,24,9,13),
        (64,60,56,52,48,44,48,36, 64,60,56,52,48,44,40,38, 64,60,56,52,48,44,43,43,56,52))
Y = (0,0,0,0,0,0,13,18, 4,4,4,4,4,4,21,15, 8,8,8,8,8,8,18,13,12,12)
PINS = {key:(side,PEAK[side][i],Y[i]) for side,keys in enumerate(POSITIONS) for i,key in enumerate(keys)}


def level(mode,key,frame,strikes,fn):
    side,x,y = PINS[key]
    if mode == 3:
        return 80 if fn else 0
    if mode == 4:
        d = abs(frame%68 - x)
        d = min(d,68-d)
        return (72,67,54,36,18,5)[d] if d<6 else 0
    if mode == 12:
        u = 48-abs(frame%96-48)
        return 4+u*u*(144-2*u)*44//(48**3)
    if mode == 11:
        column = ((64-x if side else x)+2)//4
        tail = (frame+column*17+column**2*3+side*11-y)%37
        return max(0,9-tail)*8
    if mode == 13:
        r = max(0,16-strikes.get(key,16))
        return r+r*r*56//256
    v = 0
    if mode == 10:
        for j,age in strikes.items():
            other,a,b = PINS[j]
            if other == side and age < 24:
                dx,dy = abs(x-a),abs(y-b)
                delta = abs(age*2-max(dx,dy)-min(dx,dy)//2)
                v = max(v,(5-delta)*(24-age)*3//5)
    return v
