using System;
using System.Drawing;
using System.IO;

namespace LaputaSnap
{
    /// <summary>
    /// 贴图窗口顶栏图标：由 frontend/index.html 主工具栏同源 SVG 渲染成 PNG 后内嵌，
    /// 保证与主菜单 / OCR 面板图标完全同形同笔触（24 网格、2px 描边、圆头圆角）。
    /// 浅色顶栏使用深色描边版本。
    /// </summary>
    internal static class PinIcons
    {
        private const string B64PinOn = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAFNUlEQVR4nOybW4gbVRjH/98ka7MRFRVx1VorVOiDeAd3BVvfXFCsl7XrBdHiaxGpWm33lu5urejDim8+iFjBS1UQi1j1QawoQqtdKwhKvVSLd0W03ck2yXz+J2CbTSbJmTOTZGXyY5dkz/lyLv/5zpc535l1kHAcJJw0YiYzocvQg+XQmMUVeCjgu/wW+R4xIoiBzKReLQ4e49uL2eCJaCEKHOHLZ5RjozsuHyIi0QTIaaY3xYkL7pOYxDRFlRIAM24Jo8hJHpZEWgK9abzEWa9BBxApL7EHOIalLnAbLLFep73TenunJl8JxzCcnVbrcdi5bU77sil8yU+fjMWA4s+5FFZis/yGkFgtAbrdWr7UTJ7r8vWig6nCiHyKFtCzVS9Le5ig+9+woEJwWraEm+eApxES2xhwTnUBo/NBd0xuQgvxhS1w2fVO6Q8UYemCyuq/DbGNAWcFlO1Hm+DkPw8oPhsWWAkgikMBxaegTWhQX4qfYIGVAFzrs9VljKarspN6OVpM76QOsK+rqsspilXcsYoBXhqzKS+gwsFefj3u5mj0WJngZ0/w3PyIvIUQsB0/ngyzpb6KtsQXOshe03YCWN+9cYCv8sO3mNqXBNdThDdNbBnkhjjTV2AI1X7RHZU7YIH1jZBbxD3s+ICpvXi4ztgWGDS19cfgZnEvLLHfseXksKcY5AD2mphzUqfDELZ5kpGdYo+mcC02iAtLIm1Z58fka3rCAMPBGAddaGgsoZZbw3Fx4kfZ5wg3Qv35TfINIhA9H5CTIrdi07w9fiqbxmoKsYozvYs1Z1ZZesZtCkoBpb9w4ts9B+/PF/EB+/0bMRBfQoQD4q3oTr7bySC2nEFsqMrC3NsUqWp/obC7eae5ETGT+JRYVwAknK4ASDhdAZBwuidDaB/R7gS1NecOrfEAwSU1ZYpfYYri94A2L0QLiF0A5gke5KVaEVD1Lcw5WF3ANley7fsRM7EJ4B9O8HcfB/pEUH0phbdhSFHxTlA5257JTun+KAchAW1Ggzm6Kynjk2yov55NeSMzKqsRAm6oPuKGaqBBmx8zybJ+blw+QQSsBVgypRekBDN82zDTw4G6TIf1Hx2RUGlz/xCkR9F0ctwiv8HousHPTcACqyWQmdZHOPmvAKM017qwk/fxD0E8D3c3s/NPiTiWA/SYh2BBaAH8QMQPbWtqqHhGiziXrv8yLMmPy3YvhfPpRc83s6UQj3Ns6xGSUEuAwecKvuxpZEOXfIFp84n5TWKcMDVhyTZd4RSxlRNd28iuILiU3jMLQ8J6wGTdGsWuooeLmLW5M+7J+/htsu1hvw+/r3p2PDzdghCYe8CjekbWq72Z4RU/zDzdEHP+xl9zccAgPMir9xo9IltdN1fEqUzR/WXSjrEHcPLn1ala1+7J+zDq76InBJ4H9Dh1x1pDmERl4OmrewLaPvljfafxblC5kzI/KjcWgK6eCax4WP5Bp9gsfwQVO1q7LOphvht0Kg48K8hM6TWwpKRY5r/yezzWZ/8WHM42wVwADxLkL47gPYSE3lSOvs5/7Wn5p3z0GwshTqHamQ84jjT5u40YC8CrM4f/CTy0PWJqaxwEveDncuLDeNU2xymZP69kLEB+VPwkxY0c6D4sVvyxKda4OTlk+pGOrD5uWnaw41sryxgYd/i3umgz3bQ4Ek5XACScrgBIOF0BkHC6AiDhdEYAxY8BpVbP+0elIwLw8PNZinD8SU++L5d1gM6lInLal/H/04vkS/iCaWzz5wdipIO5mMVB4oPgvwAAAP//oGRzHwAAAAZJREFUAwCGAocoPKPwkQAAAABJRU5ErkJggg==";

        private const string B64PinOff = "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";

        private const string B64Reset = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAADuUlEQVR4nOyZTUgUYRjH/8/sKvQBFUF26IMORZci+jpEh/KwlWtWa3sphG3tkhDhyererS+6BJGrEEK0upbfiSUdojAC69LJQ3TJrINJGa0zT8+YQuo4Y+Ps8o6zP9jd2Xne9zA/3vd9nvcdDQFHQ8ApCEDAKQhAwAm8gNBCG5bFE7u2bNgxNjT0PoslBDk1iMTPbykCp+VyD9wxDObGzubUZSiI4xSQh38I9w9vUgKiuujp6hooSNguKMN+vfzshwcw8W4oiO0I6Eo3foZXMH2HgoSRD5jHQEYDFMQTAcx8R4PWOl9c+00f2tpSw1AQj0YA1ejMfd0t9e3wGZ4UQkQIyydzrLL6OHyGZ5WgXyW4EsCM+1b3TQmahrbyePIUfII7AWQ8hc6lDP5lFTeYHvllJLieAp2ZVD/pKLOS4Kfp4EqAxtrkHmIpSFj0Iuh3CZ5kAT9L8CwN+lWCowAGRmffM8j4ZtXWlCACotJrfHZsOkVG48kKKMRCRkDPrP9fsyh6O1/j7nTDcwNcbiXhL9QUOXFuIxTBUcDPET1hMOrksksKoFusY29f+t6oXR8HCSvDYYpCERyPxBbDsfi5UtklPpt9X9f1/T2ZxjdQgJyeCpsjgZgOT54HTCFrxBVVHt4kpyNgmvJ41SbDKK6UKTTQnal/CYXIiwCVKbwZQsAJvID8nAr/B0fjyYMhxt5sllt6nzR8Qo5RahGMnk5elZr5mnltluAM44Sk0hfIIcoIOBpL7AuFQgMz7/K4WVGa9QRyhDJTQAuFDsy9S8tkkeqQinJBEspi1ZtlVbtExNukfO/vbk7dcOqjziKo47FUiT/mBkwJZEootet+6GRiNWk8KLvOWukT1Yiul8Wrm+CAMgK6MvUfZT6esY46S1heFN4n68fqGb2Yj8ABpdJgZzrVZhiokJJ5Ym5UJLDWHo0lD1t2Now1c7vQWjigXB1gvl4TATFLCYTl0KhjXgkuULIQyqcEZSvBfElQuhTOhwTl9wKmBMnrlZbBKQlOKdIOX2yGzOxA4JhlUCSYKZI0OgQX+GY32JFOtdqlSPm6ABf4ajtsuya4xHfnAV5LUO484F+OVya2M4XXW4TGZKt8V4b+RSwSJQVUVJwvmSjmXoOwc/JkwBJvdvJKTgG92KilyYfPPUoKYEIJPCJyqmqdXVxJAcR4B0/gV72tD77YtVBSQGdz6rYcjtyUzwhcIivH6yy0s07tltyboUikakV4VWhrV7pxcCHtC6/GEHAKAhBwCgIQcAIv4A8AAAD//40rCtcAAAAGSURBVAMADyB7G5DiVAkAAAAASUVORK5CYII=";

        private const string B64Copy = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAEuElEQVR4nOyaXWgcVRTH/2cmaZOAiEVL/UhbUSmNolEQH5SSh5A0u01bkgxIUPKxIVDUl2rf/CjiQ7WK4ougbhKp2IdNVGyzjS82ilYtarVIsFQQ+2LBD7Bqosa5xzNJoM3O3d3Z9M5mk5kf7M7smXt35v7n3nvOPTMWIo6FiBMLgIgTeQGqghZMdvQ3w6JGBjeAsBmhikcz8nWGoKZI8fGjYyNnERJUrEB7+2CdqvnvsBTdiWWAGf8w8yPHxoZeQwgUFKBtd89NVG2PE2gLlhvGG+Oj6V4Yxs53wHEce9aq/YCIbkUlQGi8peFOnJ069SEMknccT/MVTxPhdlQU9Pj2zgGj15R3EmTCXt34kEnwAjF9w8QK4VEnw+7uXKPckCoL6lHZ7YEhtAJsd/rvkwuoybUr5seOjQ69gDLQ6qTW2cyHZQi2XGoXEZphEO0QsJiaNOaT5Wq8x/uZ9G8u0UP+I3RdizNwIwyhnwMIt/lsjB9RZkSE73X2NVCNMIRWAALbqGCYKXAAV4x4LYCIEy+GUAaancErq1211bZQU2pdiTt0toYdXQNNc/su/zL+TvpbLJHQBGhz+q4Rd/qyBFRNBHeDF3QzzCAxyn4JxOZ/SAuSTsoT5Yz8SmczQwdL+a9QhkBbZ6qdYH0nUcv9crEbUAa8BZt8nkt09X+W6EhtClpPK4AsQX1hLnvWACSd/p2WhfckjF4HAzDrhkB+JHK8RyK5k8lk91UIQJ44gCiILRfJHVwtJUdgkqJn1VQhWs91tUNByup7gOZuB+kBkjh5UzaBlA8ML/SCue28gQKIIkV2J5xUd7Fy2klQTmD5/7DwaRNOr4x1atUc+sFV9HD1v9bkkSOvTsMw3nmJ7R65wAP+ozwgX28Vqm/MCygX9bYugGb1wMTY8AmERDYzcl42z8rkV0++xRNdX6y+MQFs27pWZx8fDa/xiyB84TdxfbFqxtygpEdKDnKMoqAZXlRbrFq8FkDEiQVAxIkFQMSJBUDEiQXQGWXR9bvPSLwWqxB9D1B8Otckufg7sArRC8DW17kmWQxvSnSl3m3t6LsLqwjtajD7dvojSW1JppUWPSITEXZV2dYuLwlZiLlMLs9XqHTyToIusAdLhObSJ17jTeWBwyOvABOZoY/l8g/hMqDKb39hNzj9szsoebgXmXlJTVkB7S8swOTkyN/Z0fReRdgmbuCEjO2/UAqVPwUES4l5w0E293r7O5wHNyp3zWbLokXiKSh5AkRPXbTwwjxQ2ZScEzyaOXRONudy7YnO/vWL+9MKuP2IQ2FzAhCpn3R278kwygGR74GMzFnni1UzJsDsBfcrnX0tuy0oB4Sk34Qvi1cziESI3kvNN+fa5U4cFEd63IY1A8MwuzcwUbdMuG3+Y3hGvNgTheobfT9AGvqKeALfq3Ri2ycOYR+HERmIM9LfRZ6xaLboC9ZGJ8FsZuNLovopVAJMTy54rIIY9gL7lWLqlZ0/sazwp+Oj6eeDlDTuBifGXj+tXNoqnf0TlB12ZZgdqMMfTUFrhBqtJJ2+PdIVt8lZPEG26N4/vmyYf5VmTMn/T8kDyuHs2PDnpVRfGeFaiMSRICJOLAAiTiwAIk7kBfgfAAD//5EpWroAAAAGSURBVAMAL21eeQPdNTcAAAAASUVORK5CYII=";

        private const string B64Save = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAEPklEQVR4nOybz28bRRTHv2+SFBSkRgJUQJX4G0BwKEi0QkhpbAfa1F6CWlI1P66cuIcDf0AviBNx+BlQ1zZQajscUBEcAmrVlhNIBJCQQEiIIkFFKuqdxxtbSK13No0z66zT3Y9k2Z6Znffe1zPeNzO2QspRSDmZAEg5qRdgGAmRL81OgtSL7Tes321Uls8hAQgJMOnNTTGodnMZsz4qInyMHSaRKcBMR0KFpJ5GAiQ1BUZDJcwPIQGyuwBSTiYAUk4mAFJOJgBSTiYAUk4mAFJOJgBSTmwC5L1Tj4yPz9yDPmNsGFuICWcBxJkH86X5S4Shy8Nje34pFGcPo0+YvofHRn41tvKluQvjUzP74EgMI0CtEOFR80r218ag1GqhtHAMMZMvzhVN3wTa27ZF9Pjw0Mg7cMRJAPPpi0PhrSziatvhmMh5syVSVAmZIRp/ZurkfXDASYCG/+Zv8vSzrc44bByHI4XSvKeg/Ijqnz778O0/4IDzFAjAL8iG3oa9c+W7iCCj6HmZV2fstbyhAzoOR5wFWPXLa6JCgcHX7Qbog1xx/ih6xFxDCiu2urYtsdmsvfEVHInlNlivlc9TgLy49m+4loaU4kovIuS8hWlzjbm2u84Eb2wZm4iB2PKAtkOan3MVwQRPrN+3BW/6jjP4tmeImXYeoOisdL0nXMuBhjqhmIti2bulhvkMk6qZ4OXb3eKXCCsC16vLnyJG+nI0ZkSQYM5JGKGDFwlURjF9LfP7wM3lmnlNnDlgC16uaIkwk3EHb+jb2aAM92cllFqECOiO01bWKUdLHsea1aVP0Af6thgyDhOxNRmiLere7+ANfV0N1v3yWQ3tYZtI8F4/gzdEfhTmCFuDpjuO8FvNSrmJbWLSYskMTULTEZzDlm+dAhywxnSjWq5im2zVf6sAJnuzpJ+TdX+pjm2S9+aPizGzeFGbC+AefC/+W6eAzNEJS3EBDjT8pRWJe0Ze6k2aadfgDb34HyGALGu7YdwPR/4XgdtDIGzB1LkGb+jF/x3fEjMiEPNr3eWacdrUYYdJZE9QEpqXdMCvykj43Ty01q+sVssvIwES+5VYs1ZelKdFJEy2K4yUkwmAlJMJgJRjFUCy8gC7GSZLqsnWmOwjgPFjuE88gF0D7+8u0UQ/2FpGCMBXuoskvz5Y8BYew4Az4c09IcvKJ7vLFdMlW3t7JqiHrkDZFm18UZa1X3TWLYNIe0F90FYTtFpWASI3ROTE9yPp7QjuCLgiu1PWnanIu8A/dJf5N8c6dj/rV/H3yajKSAE+91+/pm+0JmSn5iJ2KbLSvICAD6/5/kZUm6HNOlj/7ps/9+8bWx4ZvfeGTJan6DbtBwc5RGEsNioPn/r+29NXN2u55XOBXO7EXozefUgRH+LODyIGTYxA7v6X5XvwvL52/ctm872/tnJRIn+aGiSyVBgpJxMAKec/AAAA///09NIBAAAABklEQVQDAKUAnn0NoShMAAAAAElFTkSuQmCC";

        private const string B64Min = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAA+0lEQVR4nOzUsWoCQRSF4X/GQEgZHyEhbSDPlCoJgaRIGViwtFAQtfKZBGu1tbPVxh1dn+DaDZzz1Xdg9t/hZsRlxDkA4hwAcQ6AOAdAnAMgzgEQ5wCIcwDEOQDiHABxDoA4B0CcAyBOPsDdLcMfP81TznwVeKNUFi/RJljmXm82Gf5v4seC3n+b/n1ifTnwSM0K+yO8LEbNPjIe/osPhdfqP76T6Hd3jY57CUYHD4lV97yoXCnsrncNCu+Azvff4Lk9nT5rXoJty3Q+brbxY+K8AxDnAIhzAMQ5AOIcAHEOgDgHQJwDIM4BEOcAiHMAxDkA4hwAcQ6AuDMAAAD//wmaa8gAAAAGSURBVAMAMR8qd0iFOFAAAAAASUVORK5CYII=";

        private const string B64Close = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAACy0lEQVR4nOyay24TMRSGf094Ct4CKSCChETEmoegBYneFskOiaRJF2xTJEgWpbDnEWABrCiiqngEUJdlB9vYzMkFQpnpJGd8zlSyP6mSW6tj/188ru06QeAkCJwoAIETBSBwogAEThSAwIkCEDjBC7gCJo/ae9dqzu5Q2QDD54PeMRTZbvXqDtgs274Bg612/y7g3uLvCLLWmQejwe5rKLDR6t83cIfGTPvvHJyxSePFs+5nrAjrFXDOdc79bpIY95I6BmHOhyeo7BLbAQPuHHCW9axUwqutdm8NQmy2+uvUxmL4Pxj8AgOWAIOklw67cU71gcRImD7THWTV0SsAW+uDQQ0Mvhy9P6s3mqfpJ3EP/88jhn5ev9k8PT768BUeyBr2cyi8g1kf7XffgQFLAEHhKKS0hKXCl5h82QIIaQnS4YlSAggpCRrhidICCN8StMITXgQQviRohie8CSDKStAOT3gVQHAlVBGe8C6AWFVCVeEnnYEgFIz2CMhecU42UNNOVBN+2rYwRRIoYVXhCZFXYJElXofKwhPiAogCCf+gGZ5QEUAsI0E7PKF+JkgJ8+pSOQ7KqI2Ai/7ULeB9K12EioAlw89RlSAuoGiRMxv24ocqeYgvhIoWOVQuWixJTopiI2DZ5a3WyVIeIgJWXdtXKcG7AO7GpioJXgWU3dVVIcGbAF9bWm0JXgT43s9rSigtQOowQ0tCKQHSJzkaEtgCtI6xpCWwVoIbrb3bBvaj5mFG0ckSxskttfsBafgnmuEJeubsDNFmVCcusY/BgCfA4GdOzUPJdfuChIym8/p0MbwbIrbWmfxPfv59Wk47tjYc7B5CmJkEuoRhF9ofw9aeggH3fsCP643mSVq8mn59T0fEznDQewMlaMK70bhzkn4E1P4358z2aL/7CQzEj8UvO/GiJAInCkDgRAEInCgAgRMFIHCiAATObwAAAP//Ns9tCQAAAAZJREFUAwBElnEvxn8VqAAAAABJRU5ErkJggg==";

        private const string B64CloseHot = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAACpElEQVR4nOyav24TQRCHf3PwOMgWEgWORUULD0H+NEhUVEhYgoYCUdMkhpdAQqKjMASJxiEoD5Eyac+bnbuLkzhn+zy3M6do95PiZH2xd+fz7mpnfBkiJ0PkJAGInCQAkZMEIHKSAEROEoDIiV7AfQhxg/5DEF4VDco/0+T4LwxxwweP4O69bNs/QYAb9J6C6If/KWeQczP/uEu/pl9hgNvqv/C/xr5/qvp3mLkBHR79wYbIlgBlo3nwRbv4+6AamCq3gi/7J2Q0ggDpHnB66xmWQPTFL41tKOGGvR3u40bwV5xDgHAGuHf+Ma+/hn2NmVC8p6P9+ou8BPL3ECASQJPpf9/pXrX2Fy6GXw61035+0QcP7NDh8QkEiDbBhYEd3NgPrgYWZGNsFHyLPloJKMagKEE7eKa1gGIsChIsgmeCCGBCSrAKngkmgAkhwTJ4JqgApo0E6+CZ4AIYiYQugmdUBDCbSOgqeEZNANNEQtXqJHhGVQDTQAJ1FTxgIIBZKaH2BTbBMyYCmMYSDINnzAQwayUYB8+IS2ItWCXdwRjrJTBeUsy49o+25TXLTXB98PMX2ElQL4uvPeQYFVWWYXEQWnnIqVqqRZVVaB+FG53wLCpLy9BMhjY63nYlQSsdFp3tu5CgURBpldhYSwhdEguS1VlKCFkUDZrSWkkIVRZXyectJIT4YkS1mKEtQSzAsoylKUF2f8Cw98R/UfnTspKzVsLMbdndH+DorXn1tnzP3aW5Q5a9gQBpMnRW+yy5PdVz+6WEWtwZBMgEzPJR9WlXfRdZ3TZNjsZQppDg+1qYCbkf0wcIkG+Cj3vP/bR7XTbcJ/o9/QZD3KD/DBmV/SP/SJN/3yFANR2+C6QbJRE5SQAiJwlA5CQBiJwkAJGTBCByLgAAAP//73RntgAAAAZJREFUAwA89wF2HGmsagAAAABJRU5ErkJggg==";

        private const string B64CloseRed = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAACpElEQVR4nOyav24TQRCHf3PwOMgWEgWORUULD0H+NEhUVEhYgoYCUdMkhpdAQqKjMASJxiEoD5Eyac+bnbuLkzhn+zy3M6do95PiZH2xd+fz7mpnfBkiJ0PkJAGInCQAkZMEIHKSAEROEoDIiV7AfQhxg/5DEF4VDco/0+T4LwxxwweP4O69bNs/QYAb9J6C6If/KWeQczP/uEu/pl9hgNvqv/C/xr5/qvp3mLkBHR79wYbIlgBlo3nwRbv4+6AamCq3gi/7J2Q0ggDpHnB66xmWQPTFL41tKOGGvR3u40bwV5xDgHAGuHf+Ma+/hn2NmVC8p6P9+ou8BPL3ECASQJPpf9/pXrX2Fy6GXw61035+0QcP7NDh8QkEiDbBhYEd3NgPrgYWZGNsFHyLPloJKMagKEE7eKa1gGIsChIsgmeCCGBCSrAKngkmgAkhwTJ4JqgApo0E6+CZ4AIYiYQugmdUBDCbSOgqeEZNANNEQtXqJHhGVQDTQAJ1FTxgIIBZKaH2BTbBMyYCmMYSDINnzAQwayUYB8+IS2ItWCXdwRjrJTBeUsy49o+25TXLTXB98PMX2ElQL4uvPeQYFVWWYXEQWnnIqVqqRZVVaB+FG53wLCpLy9BMhjY63nYlQSsdFp3tu5CgURBpldhYSwhdEguS1VlKCFkUDZrSWkkIVRZXyectJIT4YkS1mKEtQSzAsoylKUF2f8Cw98R/UfnTspKzVsLMbdndH+DorXn1tnzP3aW5Q5a9gQBpMnRW+yy5PdVz+6WEWtwZBMgEzPJR9WlXfRdZ3TZNjsZQppDg+1qYCbkf0wcIkG+Cj3vP/bR7XTbcJ/o9/QZD3KD/DBmV/SP/SJN/3yFANR2+C6QbJRE5SQAiJwlA5CQBiJwkAJGTBCByLgAAAP//73RntgAAAAZJREFUAwA89wF2HGmsagAAAABJRU5ErkJggg==";

        private static Bitmap _pinOn;
        private static Bitmap _pinOff;
        private static Bitmap _reset;
        private static Bitmap _copy;
        private static Bitmap _save;
        private static Bitmap _min;
        private static Bitmap _close;
        private static Bitmap _closeHot;
        private static Bitmap _closeRed;
        private static Bitmap FromBase64(string b64)
        {
            byte[] raw = Convert.FromBase64String(b64);
            using (var ms = new MemoryStream(raw))
            using (var src = Image.FromStream(ms))
            {
                return new Bitmap(src);
            }
        }

        public static Bitmap PinOn
        {
            get
            {
                if (_pinOn == null) _pinOn = FromBase64(B64PinOn);
                return _pinOn;
            }
        }

        public static Bitmap PinOff
        {
            get
            {
                if (_pinOff == null) _pinOff = FromBase64(B64PinOff);
                return _pinOff;
            }
        }

        public static Bitmap Reset
        {
            get
            {
                if (_reset == null) _reset = FromBase64(B64Reset);
                return _reset;
            }
        }

        public static Bitmap Copy
        {
            get
            {
                if (_copy == null) _copy = FromBase64(B64Copy);
                return _copy;
            }
        }

        public static Bitmap Save
        {
            get
            {
                if (_save == null) _save = FromBase64(B64Save);
                return _save;
            }
        }

        public static Bitmap Min
        {
            get
            {
                if (_min == null) _min = FromBase64(B64Min);
                return _min;
            }
        }

        public static Bitmap Close
        {
            get
            {
                if (_close == null) _close = FromBase64(B64Close);
                return _close;
            }
        }

        public static Bitmap CloseHot
        {
            get
            {
                if (_closeHot == null) _closeHot = FromBase64(B64CloseHot);
                return _closeHot;
            }
        }

        public static Bitmap CloseRed
        {
            get
            {
                if (_closeRed == null) _closeRed = FromBase64(B64CloseRed);
                return _closeRed;
            }
        }

    }
}
