"""Modelli pronti (preset) dei componenti più diffusi e riconoscimento del modello da un codice letto.

I preset riempiono il modulo "nuovo componente": nome, categoria, produttore, modello, codice oggetto
(il part number) e caratteristiche. Il riconoscimento prova prima il part number esatto, poi decodifica
gli schemi di sigla più comuni delle RAM (Kingston, Corsair, Crucial, G.Skill, Samsung, SK Hynix):
così anche un modulo non in elenco viene compilato in buona parte. I dati vanno sempre verificati
sull'etichetta del pezzo.
"""
import re
from dataclasses import dataclass, field

RAM_FIELDS = ("Capacita (GB)", "Tipo", "Velocita (MHz)", "Form factor")
# tipo memoria: (marca, linea, part number, generazione, form, GB totali, moduli, MT/s, CL, volt)
RAM = [
    # ---- Kingston ValueRAM DDR (DDR1) ----
    ("Kingston", "ValueRAM", "KVR400X64C3A/512", "DDR", "DIMM", 0.5, 1, 400, 3, 2.6),
    ("Kingston", "ValueRAM", "KVR400X64C3A/1G", "DDR", "DIMM", 1, 1, 400, 3, 2.6),
    ("Kingston", "ValueRAM", "KVR333X64C25/512", "DDR", "DIMM", 0.5, 1, 333, 2.5, 2.5),
    ("Kingston", "ValueRAM", "KVR333X64C25/1G", "DDR", "DIMM", 1, 1, 333, 2.5, 2.5),
    ("Kingston", "ValueRAM", "KVR400X64SC3A/512", "DDR", "SO-DIMM", 0.5, 1, 400, 3, 2.6),
    ("Kingston", "ValueRAM", "KVR400X64SC3A/1G", "DDR", "SO-DIMM", 1, 1, 400, 3, 2.6),
    # ---- Kingston ValueRAM DDR2 ----
    ("Kingston", "ValueRAM", "KVR533D2N4/1G", "DDR2", "DIMM", 1, 1, 533, 4, 1.8),
    ("Kingston", "ValueRAM", "KVR667D2N5/1G", "DDR2", "DIMM", 1, 1, 667, 5, 1.8),
    ("Kingston", "ValueRAM", "KVR667D2N5/2G", "DDR2", "DIMM", 2, 1, 667, 5, 1.8),
    ("Kingston", "ValueRAM", "KVR800D2N6/1G", "DDR2", "DIMM", 1, 1, 800, 6, 1.8),
    ("Kingston", "ValueRAM", "KVR800D2N6/2G", "DDR2", "DIMM", 2, 1, 800, 6, 1.8),
    ("Kingston", "ValueRAM", "KVR667D2S5/1G", "DDR2", "SO-DIMM", 1, 1, 667, 5, 1.8),
    ("Kingston", "ValueRAM", "KVR667D2S5/2G", "DDR2", "SO-DIMM", 2, 1, 667, 5, 1.8),
    ("Kingston", "ValueRAM", "KVR800D2S6/2G", "DDR2", "SO-DIMM", 2, 1, 800, 6, 1.8),
    # ---- Kingston ValueRAM DDR3 ----
    ("Kingston", "ValueRAM", "KVR1333D3N9/2G", "DDR3", "DIMM", 2, 1, 1333, 9, 1.5),
    ("Kingston", "ValueRAM", "KVR1333D3N9/4G", "DDR3", "DIMM", 4, 1, 1333, 9, 1.5),
    ("Kingston", "ValueRAM", "KVR13N9S8/4", "DDR3", "DIMM", 4, 1, 1333, 9, 1.5),
    ("Kingston", "ValueRAM", "KVR16N11/4", "DDR3", "DIMM", 4, 1, 1600, 11, 1.5),
    ("Kingston", "ValueRAM", "KVR16N11S8/4", "DDR3", "DIMM", 4, 1, 1600, 11, 1.5),
    ("Kingston", "ValueRAM", "KVR16N11/8", "DDR3", "DIMM", 8, 1, 1600, 11, 1.5),
    ("Kingston", "ValueRAM", "KVR1333D3S9/4G", "DDR3", "SO-DIMM", 4, 1, 1333, 9, 1.5),
    ("Kingston", "ValueRAM", "KVR16S11S8/4", "DDR3", "SO-DIMM", 4, 1, 1600, 11, 1.5),
    ("Kingston", "ValueRAM", "KVR16S11/8", "DDR3", "SO-DIMM", 8, 1, 1600, 11, 1.5),
    ("Kingston", "ValueRAM", "KVR16LS11/8", "DDR3", "SO-DIMM", 8, 1, 1600, 11, 1.35),
    ("Kingston", "ValueRAM", "KVR16LN11/8", "DDR3", "DIMM", 8, 1, 1600, 11, 1.35),
    # ---- Kingston ValueRAM DDR4 ----
    ("Kingston", "ValueRAM", "KVR21N15S8/8", "DDR4", "DIMM", 8, 1, 2133, 15, 1.2),
    ("Kingston", "ValueRAM", "KVR24N17S8/8", "DDR4", "DIMM", 8, 1, 2400, 17, 1.2),
    ("Kingston", "ValueRAM", "KVR24N17D8/16", "DDR4", "DIMM", 16, 1, 2400, 17, 1.2),
    ("Kingston", "ValueRAM", "KVR26N19S6/4", "DDR4", "DIMM", 4, 1, 2666, 19, 1.2),
    ("Kingston", "ValueRAM", "KVR26N19S8/8", "DDR4", "DIMM", 8, 1, 2666, 19, 1.2),
    ("Kingston", "ValueRAM", "KVR26N19S8/16", "DDR4", "DIMM", 16, 1, 2666, 19, 1.2),
    ("Kingston", "ValueRAM", "KVR26N19D8/16", "DDR4", "DIMM", 16, 1, 2666, 19, 1.2),
    ("Kingston", "ValueRAM", "KVR32N22S6/8", "DDR4", "DIMM", 8, 1, 3200, 22, 1.2),
    ("Kingston", "ValueRAM", "KVR32N22S8/8", "DDR4", "DIMM", 8, 1, 3200, 22, 1.2),
    ("Kingston", "ValueRAM", "KVR32N22S8/16", "DDR4", "DIMM", 16, 1, 3200, 22, 1.2),
    ("Kingston", "ValueRAM", "KVR32N22D8/32", "DDR4", "DIMM", 32, 1, 3200, 22, 1.2),
    ("Kingston", "ValueRAM", "KVR21S15S8/8", "DDR4", "SO-DIMM", 8, 1, 2133, 15, 1.2),
    ("Kingston", "ValueRAM", "KVR24S17S8/8", "DDR4", "SO-DIMM", 8, 1, 2400, 17, 1.2),
    ("Kingston", "ValueRAM", "KVR26S19S6/4", "DDR4", "SO-DIMM", 4, 1, 2666, 19, 1.2),
    ("Kingston", "ValueRAM", "KVR26S19S8/8", "DDR4", "SO-DIMM", 8, 1, 2666, 19, 1.2),
    ("Kingston", "ValueRAM", "KVR26S19S8/16", "DDR4", "SO-DIMM", 16, 1, 2666, 19, 1.2),
    ("Kingston", "ValueRAM", "KVR32S22S6/8", "DDR4", "SO-DIMM", 8, 1, 3200, 22, 1.2),
    ("Kingston", "ValueRAM", "KVR32S22S8/16", "DDR4", "SO-DIMM", 16, 1, 3200, 22, 1.2),
    ("Kingston", "ValueRAM", "KVR32S22D8/32", "DDR4", "SO-DIMM", 32, 1, 3200, 22, 1.2),
    # ---- Kingston ValueRAM DDR5 ----
    ("Kingston", "ValueRAM", "KVR48U40BS6-8", "DDR5", "DIMM", 8, 1, 4800, 40, 1.1),
    ("Kingston", "ValueRAM", "KVR48U40BS8-16", "DDR5", "DIMM", 16, 1, 4800, 40, 1.1),
    ("Kingston", "ValueRAM", "KVR48U40BD8-32", "DDR5", "DIMM", 32, 1, 4800, 40, 1.1),
    ("Kingston", "ValueRAM", "KVR52U42BS8-16", "DDR5", "DIMM", 16, 1, 5200, 42, 1.1),
    ("Kingston", "ValueRAM", "KVR56U46BS8-16", "DDR5", "DIMM", 16, 1, 5600, 46, 1.1),
    ("Kingston", "ValueRAM", "KVR56U46BD8-32", "DDR5", "DIMM", 32, 1, 5600, 46, 1.1),
    ("Kingston", "ValueRAM", "KVR48S40BS6-8", "DDR5", "SO-DIMM", 8, 1, 4800, 40, 1.1),
    ("Kingston", "ValueRAM", "KVR48S40BS8-16", "DDR5", "SO-DIMM", 16, 1, 4800, 40, 1.1),
    ("Kingston", "ValueRAM", "KVR56S46BS8-16", "DDR5", "SO-DIMM", 16, 1, 5600, 46, 1.1),
    ("Kingston", "ValueRAM", "KVR56S46BD8-32", "DDR5", "SO-DIMM", 32, 1, 5600, 46, 1.1),
    # ---- Kingston HyperX / FURY ----
    ("Kingston", "HyperX Fury", "HX316C10F/4", "DDR3", "DIMM", 4, 1, 1600, 10, 1.5),
    ("Kingston", "HyperX Fury", "HX316C10F/8", "DDR3", "DIMM", 8, 1, 1600, 10, 1.5),
    ("Kingston", "HyperX Fury", "HX318C10F/8", "DDR3", "DIMM", 8, 1, 1866, 10, 1.5),
    ("Kingston", "HyperX Fury", "HX426C16FB3/8", "DDR4", "DIMM", 8, 1, 2666, 16, 1.2),
    ("Kingston", "HyperX Fury", "HX426C16FB3/16", "DDR4", "DIMM", 16, 1, 2666, 16, 1.2),
    ("Kingston", "HyperX Fury", "HX432C16FB3/8", "DDR4", "DIMM", 8, 1, 3200, 16, 1.35),
    ("Kingston", "HyperX Fury", "HX432C16FB3/16", "DDR4", "DIMM", 16, 1, 3200, 16, 1.35),
    ("Kingston", "FURY Beast", "KF426C16BB/8", "DDR4", "DIMM", 8, 1, 2666, 16, 1.2),
    ("Kingston", "FURY Beast", "KF432C16BB/8", "DDR4", "DIMM", 8, 1, 3200, 16, 1.35),
    ("Kingston", "FURY Beast", "KF432C16BB/16", "DDR4", "DIMM", 16, 1, 3200, 16, 1.35),
    ("Kingston", "FURY Beast", "KF432C16BBK2/16", "DDR4", "DIMM", 16, 2, 3200, 16, 1.35),
    ("Kingston", "FURY Beast", "KF432C16BBK2/32", "DDR4", "DIMM", 32, 2, 3200, 16, 1.35),
    ("Kingston", "FURY Beast", "KF436C17BB/16", "DDR4", "DIMM", 16, 1, 3600, 17, 1.35),
    ("Kingston", "FURY Impact", "KF432S20IB/16", "DDR4", "SO-DIMM", 16, 1, 3200, 20, 1.2),
    ("Kingston", "FURY Beast", "KF552C40BB-16", "DDR5", "DIMM", 16, 1, 5200, 40, 1.25),
    ("Kingston", "FURY Beast", "KF552C40BBK2-32", "DDR5", "DIMM", 32, 2, 5200, 40, 1.25),
    ("Kingston", "FURY Beast", "KF556C40BB-16", "DDR5", "DIMM", 16, 1, 5600, 40, 1.25),
    ("Kingston", "FURY Beast", "KF556C40BBK2-32", "DDR5", "DIMM", 32, 2, 5600, 40, 1.25),
    ("Kingston", "FURY Beast", "KF560C40BB-16", "DDR5", "DIMM", 16, 1, 6000, 40, 1.35),
    ("Kingston", "FURY Beast", "KF560C40BBK2-32", "DDR5", "DIMM", 32, 2, 6000, 40, 1.35),
    ("Kingston", "FURY Impact", "KF548S38IB-16", "DDR5", "SO-DIMM", 16, 1, 4800, 38, 1.1),
    # ---- Corsair ----
    ("Corsair", "Vengeance", "CMZ8GX3M2A1600C9", "DDR3", "DIMM", 8, 2, 1600, 9, 1.5),
    ("Corsair", "Vengeance", "CMZ16GX3M2A1600C10", "DDR3", "DIMM", 16, 2, 1600, 10, 1.5),
    ("Corsair", "Value Select", "CMSO8GX3M1A1333C9", "DDR3", "SO-DIMM", 8, 1, 1333, 9, 1.5),
    ("Corsair", "Vengeance LPX", "CMK8GX4M1E3200C16", "DDR4", "DIMM", 8, 1, 3200, 16, 1.35),
    ("Corsair", "Vengeance LPX", "CMK16GX4M1E3200C16", "DDR4", "DIMM", 16, 1, 3200, 16, 1.35),
    ("Corsair", "Vengeance LPX", "CMK16GX4M2B3200C16", "DDR4", "DIMM", 16, 2, 3200, 16, 1.35),
    ("Corsair", "Vengeance LPX", "CMK32GX4M2E3200C16", "DDR4", "DIMM", 32, 2, 3200, 16, 1.35),
    ("Corsair", "Vengeance LPX", "CMK16GX4M2D3600C18", "DDR4", "DIMM", 16, 2, 3600, 18, 1.35),
    ("Corsair", "Vengeance RGB Pro", "CMW16GX4M2C3200C16", "DDR4", "DIMM", 16, 2, 3200, 16, 1.35),
    ("Corsair", "Vengeance", "CMSX8GX4M1A2666C18", "DDR4", "SO-DIMM", 8, 1, 2666, 18, 1.2),
    ("Corsair", "Vengeance", "CMSX16GX4M1A2666C18", "DDR4", "SO-DIMM", 16, 1, 2666, 18, 1.2),
    ("Corsair", "Vengeance", "CMK32GX5M2B5200C40", "DDR5", "DIMM", 32, 2, 5200, 40, 1.25),
    ("Corsair", "Vengeance", "CMK32GX5M2B5600C36", "DDR5", "DIMM", 32, 2, 5600, 36, 1.25),
    ("Corsair", "Vengeance", "CMK32GX5M2B6000C30", "DDR5", "DIMM", 32, 2, 6000, 30, 1.4),
    # ---- Crucial ----
    ("Crucial", "Basics", "CT51264BA160B", "DDR3", "DIMM", 4, 1, 1600, 11, 1.35),
    ("Crucial", "Basics", "CT102464BA160B", "DDR3", "DIMM", 8, 1, 1600, 11, 1.35),
    ("Crucial", "", "CT8G4DFS824A", "DDR4", "DIMM", 8, 1, 2400, 17, 1.2),
    ("Crucial", "", "CT8G4DFS832A", "DDR4", "DIMM", 8, 1, 3200, 22, 1.2),
    ("Crucial", "", "CT16G4DFRA32A", "DDR4", "DIMM", 16, 1, 3200, 22, 1.2),
    ("Crucial", "", "CT8G4SFS832A", "DDR4", "SO-DIMM", 8, 1, 3200, 22, 1.2),
    ("Crucial", "", "CT16G4SFRA32A", "DDR4", "SO-DIMM", 16, 1, 3200, 22, 1.2),
    ("Crucial", "Ballistix", "BL8G32C16U4B", "DDR4", "DIMM", 8, 1, 3200, 16, 1.35),
    ("Crucial", "Ballistix", "BL16G32C16U4B", "DDR4", "DIMM", 16, 1, 3200, 16, 1.35),
    ("Crucial", "", "CT16G48C40U5", "DDR5", "DIMM", 16, 1, 4800, 40, 1.1),
    ("Crucial", "", "CT32G48C40U5", "DDR5", "DIMM", 32, 1, 4800, 40, 1.1),
    ("Crucial", "", "CT16G56C46U5", "DDR5", "DIMM", 16, 1, 5600, 46, 1.1),
    ("Crucial", "", "CT16G48C40S5", "DDR5", "SO-DIMM", 16, 1, 4800, 40, 1.1),
    ("Crucial", "", "CT16G56C46S5", "DDR5", "SO-DIMM", 16, 1, 5600, 46, 1.1),
    # ---- G.Skill ----
    ("G.Skill", "Ripjaws X", "F3-12800CL9D-8GBXL", "DDR3", "DIMM", 8, 2, 1600, 9, 1.5),
    ("G.Skill", "Ripjaws V", "F4-3200C16D-16GVKB", "DDR4", "DIMM", 16, 2, 3200, 16, 1.35),
    ("G.Skill", "Ripjaws V", "F4-3200C16D-32GVK", "DDR4", "DIMM", 32, 2, 3200, 16, 1.35),
    ("G.Skill", "Trident Z Neo", "F4-3600C16D-32GTZN", "DDR4", "DIMM", 32, 2, 3600, 16, 1.35),
    ("G.Skill", "Trident Z5 RGB", "F5-6000J3636F16GX2-TZ5RK", "DDR5", "DIMM", 32, 2, 6000, 36, 1.35),
    ("G.Skill", "Flare X5", "F5-6000J3038F16GX2-FX5", "DDR5", "DIMM", 32, 2, 6000, 30, 1.35),
    # ---- Kingston: altri ----
    ("Kingston", "ValueRAM", "KVR1600D3N11/4G", "DDR3", "DIMM", 4, 1, 1600, 11, 1.5),
    ("Kingston", "ValueRAM", "KVR1333D3N9/8G", "DDR3", "DIMM", 8, 1, 1333, 9, 1.5),
    ("Kingston", "ValueRAM", "KVR667D2N5/512", "DDR2", "DIMM", 0.5, 1, 667, 5, 1.8),
    ("Kingston", "ValueRAM", "KVR26S19D8/16", "DDR4", "SO-DIMM", 16, 1, 2666, 19, 1.2),
    ("Kingston", "Server Premier ECC", "KSM32ED8/16HD", "DDR4", "DIMM", 16, 1, 3200, 22, 1.2),
    ("Kingston", "FURY Renegade", "KF436C16RB/8", "DDR4", "DIMM", 8, 1, 3600, 16, 1.35),
    ("Kingston", "FURY Renegade", "KF436C16RB1/16", "DDR4", "DIMM", 16, 1, 3600, 16, 1.35),
    ("Kingston", "FURY Renegade", "KF436C16RBK2/32", "DDR4", "DIMM", 32, 2, 3600, 16, 1.35),
    ("Kingston", "FURY Renegade", "KF560C32RS-16", "DDR5", "DIMM", 16, 1, 6000, 32, 1.35),
    ("Kingston", "FURY Renegade", "KF564C32RSK2-32", "DDR5", "DIMM", 32, 2, 6400, 32, 1.4),
    ("Kingston", "FURY Impact", "KF426S15IB/8", "DDR4", "SO-DIMM", 8, 1, 2666, 15, 1.2),
    ("Kingston", "FURY Impact", "KF432S20IBK2/32", "DDR4", "SO-DIMM", 32, 2, 3200, 20, 1.2),
    ("Kingston", "FURY Impact", "KF556S40IB-16", "DDR5", "SO-DIMM", 16, 1, 5600, 40, 1.1),
    ("Kingston", "FURY Impact", "KF548S38IBK2-32", "DDR5", "SO-DIMM", 32, 2, 4800, 38, 1.1),
    # ---- Corsair, Crucial, G.Skill: altri ----
    ("Corsair", "Dominator Platinum RGB", "CMT32GX4M2C3200C16", "DDR4", "DIMM", 32, 2, 3200, 16, 1.35),
    ("Corsair", "Dominator Platinum RGB", "CMT32GX5M2B5600C36", "DDR5", "DIMM", 32, 2, 5600, 36, 1.25),
    ("Corsair", "Vengeance", "CMK64GX5M2B5600C40", "DDR5", "DIMM", 64, 2, 5600, 40, 1.25),
    ("Corsair", "Vengeance", "CMSX16GX5M1A4800C40", "DDR5", "SO-DIMM", 16, 1, 4800, 40, 1.1),
    ("Crucial", "Pro", "CP16G4DFRA32A", "DDR4", "DIMM", 16, 1, 3200, 22, 1.2),
    ("Crucial", "Pro", "CP2K16G56C46U5", "DDR5", "DIMM", 32, 2, 5600, 46, 1.1),
    ("G.Skill", "Aegis", "F4-3200C16S-8GIS", "DDR4", "DIMM", 8, 1, 3200, 16, 1.35),
    ("G.Skill", "Ripjaws", "F4-3200C22S-16GRS", "DDR4", "SO-DIMM", 16, 1, 3200, 22, 1.2),
    ("G.Skill", "Ripjaws S5", "F5-6000J3238F16GX2-RS5K", "DDR5", "DIMM", 32, 2, 6000, 32, 1.35),
    # ---- altre frequenze e marche ----
    ("Kingston", "FURY Beast", "KF430C15BB/8", "DDR4", "DIMM", 8, 1, 3000, 15, 1.35),
    ("Kingston", "FURY Beast", "KF564C32BBK2-32", "DDR5", "DIMM", 32, 2, 6400, 32, 1.4),
    ("Corsair", "Vengeance LPX", "CMK16GX4M2A2400C14", "DDR4", "DIMM", 16, 2, 2400, 14, 1.2),
    ("Corsair", "Vengeance LPX", "CMK16GX4M2A2666C16", "DDR4", "DIMM", 16, 2, 2666, 16, 1.2),
    ("Corsair", "Vengeance LPX", "CMK16GX4M2B3000C15", "DDR4", "DIMM", 16, 2, 3000, 15, 1.35),
    ("Corsair", "Vengeance LPX", "CMK32GX4M2D3600C18", "DDR4", "DIMM", 32, 2, 3600, 18, 1.35),
    ("TeamGroup", "T-Force Vulcan Z", "TLZGD416G3200HC16CDC01", "DDR4", "DIMM", 16, 2, 3200, 16, 1.35),
    ("G.Skill", "Trident Z RGB", "F4-3200C16D-16GTZR", "DDR4", "DIMM", 16, 2, 3200, 16, 1.35),
    ("Crucial", "Ballistix", "BL2K8G36C16U4B", "DDR4", "DIMM", 16, 2, 3600, 16, 1.35),
    # ---- Samsung (OEM) ----
    ("Samsung", "", "M378B5173QH0-CK0", "DDR3", "DIMM", 4, 1, 1600, 11, 1.5),
    ("Samsung", "", "M471B5173QH0-YK0", "DDR3", "SO-DIMM", 4, 1, 1600, 11, 1.35),
    ("Samsung", "", "M378A1K43CB2-CTD", "DDR4", "DIMM", 8, 1, 2666, 19, 1.2),
    ("Samsung", "", "M378A2K43CB1-CTD", "DDR4", "DIMM", 16, 1, 2666, 19, 1.2),
    ("Samsung", "", "M471A1K43DB1-CWE", "DDR4", "SO-DIMM", 8, 1, 3200, 22, 1.2),
    ("Samsung", "", "M471A2K43EB1-CWE", "DDR4", "SO-DIMM", 16, 1, 3200, 22, 1.2),
    ("Samsung", "", "M323R2GA3BB0-CQK", "DDR5", "DIMM", 16, 1, 4800, 40, 1.1),
    ("Samsung", "", "M425R2GA3BB0-CQK", "DDR5", "SO-DIMM", 16, 1, 4800, 40, 1.1),
    # ---- SK Hynix (OEM) ----
    ("SK Hynix", "", "HMT451U6BFR8C-PB", "DDR3", "DIMM", 4, 1, 1600, 11, 1.5),
    ("SK Hynix", "", "HMA81GU6CJR8N-VK", "DDR4", "DIMM", 8, 1, 2666, 19, 1.2),
    ("SK Hynix", "", "HMA82GS6DJR8N-XN", "DDR4", "SO-DIMM", 16, 1, 3200, 22, 1.2),
]

# altri componenti molto diffusi: (categoria, marca, linea/nome, part number, caratteristiche)
OTHER = [
    ("SSD", "Samsung", "870 EVO 500 GB", "MZ-77E500B/EU", {"Capacita (GB)": 500, "Interfaccia": "SATA", "Form factor": "2,5\"", "TBW": 300}),
    ("SSD", "Samsung", "870 EVO 1 TB", "MZ-77E1T0B/EU", {"Capacita (GB)": 1000, "Interfaccia": "SATA", "Form factor": "2,5\"", "TBW": 600}),
    ("SSD", "Samsung", "980 PRO 1 TB", "MZ-V8P1T0BW", {"Capacita (GB)": 1000, "Interfaccia": "NVMe PCIe 4.0", "Form factor": "M.2 2280", "TBW": 600}),
    ("SSD", "Samsung", "990 PRO 1 TB", "MZ-V9P1T0BW", {"Capacita (GB)": 1000, "Interfaccia": "NVMe PCIe 4.0", "Form factor": "M.2 2280", "TBW": 600}),
    ("SSD", "Samsung", "990 PRO 2 TB", "MZ-V9P2T0BW", {"Capacita (GB)": 2000, "Interfaccia": "NVMe PCIe 4.0", "Form factor": "M.2 2280", "TBW": 1200}),
    ("SSD", "Kingston", "A400 240 GB", "SA400S37/240G", {"Capacita (GB)": 240, "Interfaccia": "SATA", "Form factor": "2,5\"", "TBW": 80}),
    ("SSD", "Kingston", "A400 480 GB", "SA400S37/480G", {"Capacita (GB)": 480, "Interfaccia": "SATA", "Form factor": "2,5\"", "TBW": 160}),
    ("SSD", "Kingston", "NV2 1 TB", "SNV2S/1000G", {"Capacita (GB)": 1000, "Interfaccia": "NVMe PCIe 4.0", "Form factor": "M.2 2280", "TBW": 320}),
    ("SSD", "Kingston", "KC3000 1 TB", "SKC3000S/1024G", {"Capacita (GB)": 1024, "Interfaccia": "NVMe PCIe 4.0", "Form factor": "M.2 2280", "TBW": 800}),
    ("SSD", "Crucial", "MX500 500 GB", "CT500MX500SSD1", {"Capacita (GB)": 500, "Interfaccia": "SATA", "Form factor": "2,5\"", "TBW": 180}),
    ("SSD", "Crucial", "MX500 1 TB", "CT1000MX500SSD1", {"Capacita (GB)": 1000, "Interfaccia": "SATA", "Form factor": "2,5\"", "TBW": 360}),
    ("SSD", "Crucial", "P3 1 TB", "CT1000P3SSD8", {"Capacita (GB)": 1000, "Interfaccia": "NVMe PCIe 3.0", "Form factor": "M.2 2280", "TBW": 220}),
    ("SSD", "Western Digital", "Blue SN580 1 TB", "WDS100T3B0E", {"Capacita (GB)": 1000, "Interfaccia": "NVMe PCIe 4.0", "Form factor": "M.2 2280", "TBW": 600}),
    ("GPU", "NVIDIA", "GeForce RTX 3060 12 GB", "", {"VRAM (GB)": 12, "Chipset": "GA106", "Tipo memoria": "GDDR6", "Interfaccia": "PCIe 4.0 x16", "TDP": 170}),
    ("GPU", "NVIDIA", "GeForce RTX 3070 8 GB", "", {"VRAM (GB)": 8, "Chipset": "GA104", "Tipo memoria": "GDDR6", "Interfaccia": "PCIe 4.0 x16", "TDP": 220}),
    ("GPU", "NVIDIA", "GeForce RTX 3080 10 GB", "", {"VRAM (GB)": 10, "Chipset": "GA102", "Tipo memoria": "GDDR6X", "Interfaccia": "PCIe 4.0 x16", "TDP": 320}),
    ("GPU", "NVIDIA", "GeForce RTX 4060 8 GB", "", {"VRAM (GB)": 8, "Chipset": "AD107", "Tipo memoria": "GDDR6", "Interfaccia": "PCIe 4.0 x8", "TDP": 115}),
    ("GPU", "NVIDIA", "GeForce RTX 4070 12 GB", "", {"VRAM (GB)": 12, "Chipset": "AD104", "Tipo memoria": "GDDR6X", "Interfaccia": "PCIe 4.0 x16", "TDP": 200}),
    ("GPU", "AMD", "Radeon RX 6600 8 GB", "", {"VRAM (GB)": 8, "Chipset": "Navi 23", "Tipo memoria": "GDDR6", "Interfaccia": "PCIe 4.0 x8", "TDP": 132}),
    ("GPU", "AMD", "Radeon RX 6700 XT 12 GB", "", {"VRAM (GB)": 12, "Chipset": "Navi 22", "Tipo memoria": "GDDR6", "Interfaccia": "PCIe 4.0 x16", "TDP": 230}),
    ("GPU", "AMD", "Radeon RX 7800 XT 16 GB", "", {"VRAM (GB)": 16, "Chipset": "Navi 32", "Tipo memoria": "GDDR6", "Interfaccia": "PCIe 4.0 x16", "TDP": 263}),
    ("GPU", "NVIDIA", "GeForce GTX 1060 6 GB", "", {"VRAM (GB)": 6, "Chipset": "GP106", "Tipo memoria": "GDDR5", "Interfaccia": "PCIe 3.0 x16", "TDP": 120}),
    ("GPU", "NVIDIA", "GeForce GTX 1660 Super 6 GB", "", {"VRAM (GB)": 6, "Chipset": "TU116", "Tipo memoria": "GDDR6", "Interfaccia": "PCIe 3.0 x16", "TDP": 125}),
    ("GPU", "NVIDIA", "GeForce RTX 3050 8 GB", "", {"VRAM (GB)": 8, "Chipset": "GA106", "Tipo memoria": "GDDR6", "Interfaccia": "PCIe 4.0 x8", "TDP": 130}),
    ("GPU", "NVIDIA", "GeForce RTX 3060 Ti 8 GB", "", {"VRAM (GB)": 8, "Chipset": "GA104", "Tipo memoria": "GDDR6", "Interfaccia": "PCIe 4.0 x16", "TDP": 200}),
    ("GPU", "NVIDIA", "GeForce RTX 4060 Ti 8 GB", "", {"VRAM (GB)": 8, "Chipset": "AD106", "Tipo memoria": "GDDR6", "Interfaccia": "PCIe 4.0 x8", "TDP": 160}),
    ("GPU", "NVIDIA", "GeForce RTX 4070 Super 12 GB", "", {"VRAM (GB)": 12, "Chipset": "AD104", "Tipo memoria": "GDDR6X", "Interfaccia": "PCIe 4.0 x16", "TDP": 220}),
    ("GPU", "NVIDIA", "GeForce RTX 4080 Super 16 GB", "", {"VRAM (GB)": 16, "Chipset": "AD103", "Tipo memoria": "GDDR6X", "Interfaccia": "PCIe 4.0 x16", "TDP": 320}),
    ("GPU", "NVIDIA", "GeForce RTX 4090 24 GB", "", {"VRAM (GB)": 24, "Chipset": "AD102", "Tipo memoria": "GDDR6X", "Interfaccia": "PCIe 4.0 x16", "TDP": 450}),
    ("GPU", "AMD", "Radeon RX 580 8 GB", "", {"VRAM (GB)": 8, "Chipset": "Polaris 20", "Tipo memoria": "GDDR5", "Interfaccia": "PCIe 3.0 x16", "TDP": 185}),
    ("GPU", "AMD", "Radeon RX 7600 8 GB", "", {"VRAM (GB)": 8, "Chipset": "Navi 33", "Tipo memoria": "GDDR6", "Interfaccia": "PCIe 4.0 x8", "TDP": 165}),
    ("GPU", "AMD", "Radeon RX 7900 XTX 24 GB", "", {"VRAM (GB)": 24, "Chipset": "Navi 31", "Tipo memoria": "GDDR6", "Interfaccia": "PCIe 4.0 x16", "TDP": 355}),
    ("SSD", "Samsung", "870 EVO 2 TB", "MZ-77E2T0B/EU", {"Capacita (GB)": 2000, "Interfaccia": "SATA", "Form factor": "2,5\"", "TBW": 1200}),
    ("SSD", "Samsung", "980 1 TB", "MZ-V8V1T0BW", {"Capacita (GB)": 1000, "Interfaccia": "NVMe PCIe 3.0", "Form factor": "M.2 2280", "TBW": 600}),
    ("SSD", "Crucial", "P5 Plus 1 TB", "CT1000P5PSSD8", {"Capacita (GB)": 1000, "Interfaccia": "NVMe PCIe 4.0", "Form factor": "M.2 2280", "TBW": 600}),
    ("SSD", "Western Digital", "Black SN850X 1 TB", "WDS100T2X0E", {"Capacita (GB)": 1000, "Interfaccia": "NVMe PCIe 4.0", "Form factor": "M.2 2280", "TBW": 600}),
    ("SSD", "Kingston", "NV2 500 GB", "SNV2S/500G", {"Capacita (GB)": 500, "Interfaccia": "NVMe PCIe 4.0", "Form factor": "M.2 2280", "TBW": 160}),
    ("SSD", "Kingston", "A400 960 GB", "SA400S37/960G", {"Capacita (GB)": 960, "Interfaccia": "SATA", "Form factor": "2,5\"", "TBW": 300}),
    ("HDD", "Western Digital", "Red Plus 4 TB", "WD40EFPX", {"Capacita (GB)": 4000, "Interfaccia": "SATA 6 Gb/s", "RPM": 5400, "Form factor": "3,5\""}),
    ("HDD", "Western Digital", "Red Plus 8 TB", "WD80EFPX", {"Capacita (GB)": 8000, "Interfaccia": "SATA 6 Gb/s", "RPM": 5640, "Form factor": "3,5\""}),
    ("HDD", "Western Digital", "Blue 1 TB", "WD10EZEX", {"Capacita (GB)": 1000, "Interfaccia": "SATA 6 Gb/s", "RPM": 7200, "Form factor": "3,5\""}),
    ("HDD", "Seagate", "IronWolf 4 TB", "ST4000VN006", {"Capacita (GB)": 4000, "Interfaccia": "SATA 6 Gb/s", "RPM": 5400, "Form factor": "3,5\""}),
    ("HDD", "Seagate", "IronWolf 8 TB", "ST8000VN004", {"Capacita (GB)": 8000, "Interfaccia": "SATA 6 Gb/s", "RPM": 7200, "Form factor": "3,5\""}),
    ("HDD", "Seagate", "BarraCuda 2 TB", "ST2000DM008", {"Capacita (GB)": 2000, "Interfaccia": "SATA 6 Gb/s", "RPM": 7200, "Form factor": "3,5\""}),
    ("CPU", "Intel", "Core i3-12100F", "", {"Socket": "LGA1700", "Core": 4, "Thread": 8, "Frequenza (GHz)": 3.3, "TDP": 58}),
    ("CPU", "Intel", "Core i5-10400", "", {"Socket": "LGA1200", "Core": 6, "Thread": 12, "Frequenza (GHz)": 2.9, "TDP": 65}),
    ("CPU", "Intel", "Core i5-12400F", "", {"Socket": "LGA1700", "Core": 6, "Thread": 12, "Frequenza (GHz)": 2.5, "TDP": 65}),
    ("CPU", "Intel", "Core i5-13400F", "", {"Socket": "LGA1700", "Core": 10, "Thread": 16, "Frequenza (GHz)": 2.5, "TDP": 65}),
    ("CPU", "Intel", "Core i7-9700K", "", {"Socket": "LGA1151", "Core": 8, "Thread": 8, "Frequenza (GHz)": 3.6, "TDP": 95}),
    ("CPU", "Intel", "Core i7-12700K", "", {"Socket": "LGA1700", "Core": 12, "Thread": 20, "Frequenza (GHz)": 3.6, "TDP": 125}),
    ("CPU", "Intel", "Core i7-13700K", "", {"Socket": "LGA1700", "Core": 16, "Thread": 24, "Frequenza (GHz)": 3.4, "TDP": 125}),
    ("CPU", "Intel", "Core i9-13900K", "", {"Socket": "LGA1700", "Core": 24, "Thread": 32, "Frequenza (GHz)": 3.0, "TDP": 125}),
    ("CPU", "AMD", "Ryzen 5 3400G", "", {"Socket": "AM4", "Core": 4, "Thread": 8, "Frequenza (GHz)": 3.7, "TDP": 65}),
    ("CPU", "AMD", "Ryzen 5 3600", "", {"Socket": "AM4", "Core": 6, "Thread": 12, "Frequenza (GHz)": 3.6, "TDP": 65}),
    ("CPU", "AMD", "Ryzen 5 5600", "", {"Socket": "AM4", "Core": 6, "Thread": 12, "Frequenza (GHz)": 3.5, "TDP": 65}),
    ("CPU", "AMD", "Ryzen 5 5600X", "", {"Socket": "AM4", "Core": 6, "Thread": 12, "Frequenza (GHz)": 3.7, "TDP": 65}),
    ("CPU", "AMD", "Ryzen 7 5700X", "", {"Socket": "AM4", "Core": 8, "Thread": 16, "Frequenza (GHz)": 3.4, "TDP": 65}),
    ("CPU", "AMD", "Ryzen 7 5800X3D", "", {"Socket": "AM4", "Core": 8, "Thread": 16, "Frequenza (GHz)": 3.4, "TDP": 105}),
    ("CPU", "AMD", "Ryzen 5 7600", "", {"Socket": "AM5", "Core": 6, "Thread": 12, "Frequenza (GHz)": 3.8, "TDP": 65}),
    ("CPU", "AMD", "Ryzen 7 7800X3D", "", {"Socket": "AM5", "Core": 8, "Thread": 16, "Frequenza (GHz)": 4.2, "TDP": 120}),
    ("CPU", "AMD", "Ryzen 7 9700X", "", {"Socket": "AM5", "Core": 8, "Thread": 16, "Frequenza (GHz)": 3.8, "TDP": 65}),
    ("Alimentatore", "Corsair", "RM750x 750 W", "", {"Potenza (W)": 750, "Certificazione": "80+ Gold", "Modulare": "Sì"}),
    ("Alimentatore", "Corsair", "CV550 550 W", "", {"Potenza (W)": 550, "Certificazione": "80+ Bronze", "Modulare": "No"}),
    ("Alimentatore", "Seasonic", "Focus GX-650 650 W", "", {"Potenza (W)": 650, "Certificazione": "80+ Gold", "Modulare": "Sì"}),
    ("Alimentatore", "be quiet!", "Pure Power 12 M 750 W", "", {"Potenza (W)": 750, "Certificazione": "80+ Gold", "Modulare": "Sì"}),
    ("Alimentatore", "MSI", "MAG A650BN 650 W", "", {"Potenza (W)": 650, "Certificazione": "80+ Bronze", "Modulare": "No"}),
    ("Scheda madre", "ASUS", "PRIME B550M-A", "", {'Socket': 'AM4', 'Chipset': 'B550', 'Form factor': 'Micro-ATX', 'Slot RAM': 4}),
    ("Scheda madre", "ASRock", "B450M Pro4", "", {'Socket': 'AM4', 'Chipset': 'B450', 'Form factor': 'Micro-ATX', 'Slot RAM': 4}),
    ("Scheda madre", "MSI", "B450 TOMAHAWK MAX", "", {'Socket': 'AM4', 'Chipset': 'B450', 'Form factor': 'ATX', 'Slot RAM': 4}),
    ("Scheda madre", "Gigabyte", "B550 AORUS ELITE V2", "", {'Socket': 'AM4', 'Chipset': 'B550', 'Form factor': 'ATX', 'Slot RAM': 4}),
    ("Scheda madre", "ASRock", "X570 Phantom Gaming 4", "", {'Socket': 'AM4', 'Chipset': 'X570', 'Form factor': 'ATX', 'Slot RAM': 4}),
    ("Scheda madre", "ASUS", "TUF GAMING B650-PLUS", "", {'Socket': 'AM5', 'Chipset': 'B650', 'Form factor': 'ATX', 'Slot RAM': 4}),
    ("Scheda madre", "MSI", "PRO B650M-A WIFI", "", {'Socket': 'AM5', 'Chipset': 'B650', 'Form factor': 'Micro-ATX', 'Slot RAM': 4}),
    ("Scheda madre", "ASUS", "ROG STRIX X670E-E GAMING WIFI", "", {'Socket': 'AM5', 'Chipset': 'X670E', 'Form factor': 'ATX', 'Slot RAM': 4}),
    ("Scheda madre", "Gigabyte", "B760M DS3H DDR4", "", {'Socket': 'LGA1700', 'Chipset': 'B760', 'Form factor': 'Micro-ATX', 'Slot RAM': 4}),
    ("Scheda madre", "MSI", "PRO B760M-A DDR4", "", {'Socket': 'LGA1700', 'Chipset': 'B760', 'Form factor': 'Micro-ATX', 'Slot RAM': 4}),
    ("Scheda madre", "ASUS", "PRIME H610M-E D4", "", {'Socket': 'LGA1700', 'Chipset': 'H610', 'Form factor': 'Micro-ATX', 'Slot RAM': 2}),
    ("Scheda madre", "ASUS", "PRIME Z790-P", "", {'Socket': 'LGA1700', 'Chipset': 'Z790', 'Form factor': 'ATX', 'Slot RAM': 4}),
    ("Scheda madre", "Gigabyte", "H410M S2H", "", {'Socket': 'LGA1200', 'Chipset': 'H410', 'Form factor': 'Micro-ATX', 'Slot RAM': 2}),
    ("Scheda madre", "MSI", "B460M-A PRO", "", {'Socket': 'LGA1200', 'Chipset': 'B460', 'Form factor': 'Micro-ATX', 'Slot RAM': 2}),
    ("Scheda madre", "ASUS", "PRIME B360M-A", "", {'Socket': 'LGA1151', 'Chipset': 'B360', 'Form factor': 'Micro-ATX', 'Slot RAM': 4}),
    ("Scheda di rete", "Intel", "I225-V 2,5 GbE PCIe", "", {'Velocita': '2,5 Gb/s', 'Interfaccia': 'PCIe x1', 'Porte': 1}),
    ("Scheda di rete", "TP-Link", "TX201 2,5 GbE", "", {'Velocita': '2,5 Gb/s', 'Interfaccia': 'PCIe x1', 'Porte': 1}),
    ("Scheda di rete", "Intel", "X540-T2 10 GbE", "", {'Velocita': '10 Gb/s', 'Interfaccia': 'PCIe x8', 'Porte': 2}),
    ("Scheda di rete", "Mellanox", "ConnectX-3 10 GbE SFP+", "", {'Velocita': '10 Gb/s', 'Interfaccia': 'PCIe x8', 'Porte': 1}),
    ("Scheda di rete", "Intel", "AX210 Wi-Fi 6E M.2", "", {'Velocita': 'Wi-Fi 6E 2,4 Gb/s', 'Interfaccia': 'M.2 2230', 'Porte': 0}),
    ("Scheda di rete", "TP-Link", "Archer TX3000E Wi-Fi 6", "", {'Velocita': 'Wi-Fi 6 2,4 Gb/s', 'Interfaccia': 'PCIe x1', 'Porte': 0}),
    ("Ventola", "Noctua", "NF-A12x25 PWM", "", {'Dimensione (mm)': 120, 'Connettore': '4-pin PWM', 'RPM': 2000}),
    ("Ventola", "Noctua", "NF-A14 PWM", "", {'Dimensione (mm)': 140, 'Connettore': '4-pin PWM', 'RPM': 1500}),
    ("Ventola", "Noctua", "NF-A4x10 FLX", "", {'Dimensione (mm)': 40, 'Connettore': '3-pin', 'RPM': 4500}),
    ("Ventola", "Arctic", "P12 PWM PST", "", {'Dimensione (mm)': 120, 'Connettore': '4-pin PWM', 'RPM': 1800}),
    ("Ventola", "Arctic", "P14 PWM PST", "", {'Dimensione (mm)': 140, 'Connettore': '4-pin PWM', 'RPM': 1700}),
    ("Ventola", "be quiet!", "Silent Wings 4 120 mm PWM", "", {'Dimensione (mm)': 120, 'Connettore': '4-pin PWM', 'RPM': 2500}),
    ("Ventola", "Corsair", "AF120 ELITE", "", {'Dimensione (mm)': 120, 'Connettore': '4-pin PWM', 'RPM': 2100}),
    ("CPU", "Intel", "Core i5-8400", "", {'Socket': 'LGA1151', 'Core': 6, 'Thread': 6, 'Frequenza (GHz)': 2.8, 'TDP': 65}),
    ("CPU", "Intel", "Core i3-10100", "", {'Socket': 'LGA1200', 'Core': 4, 'Thread': 8, 'Frequenza (GHz)': 3.6, 'TDP': 65}),
    ("CPU", "Intel", "Core i7-10700K", "", {'Socket': 'LGA1200', 'Core': 8, 'Thread': 16, 'Frequenza (GHz)': 3.8, 'TDP': 125}),
    ("CPU", "Intel", "Core i5-11400", "", {'Socket': 'LGA1200', 'Core': 6, 'Thread': 12, 'Frequenza (GHz)': 2.6, 'TDP': 65}),
    ("CPU", "Intel", "Core i5-14400F", "", {'Socket': 'LGA1700', 'Core': 10, 'Thread': 16, 'Frequenza (GHz)': 2.5, 'TDP': 65}),
    ("CPU", "Intel", "Core i7-14700K", "", {'Socket': 'LGA1700', 'Core': 20, 'Thread': 28, 'Frequenza (GHz)': 3.4, 'TDP': 125}),
    ("CPU", "AMD", "Ryzen 5 1600", "", {'Socket': 'AM4', 'Core': 6, 'Thread': 12, 'Frequenza (GHz)': 3.2, 'TDP': 65}),
    ("CPU", "AMD", "Ryzen 5 2600", "", {'Socket': 'AM4', 'Core': 6, 'Thread': 12, 'Frequenza (GHz)': 3.4, 'TDP': 65}),
    ("CPU", "AMD", "Ryzen 7 3700X", "", {'Socket': 'AM4', 'Core': 8, 'Thread': 16, 'Frequenza (GHz)': 3.6, 'TDP': 65}),
    ("CPU", "AMD", "Ryzen 9 5900X", "", {'Socket': 'AM4', 'Core': 12, 'Thread': 24, 'Frequenza (GHz)': 3.7, 'TDP': 105}),
    ("CPU", "AMD", "Ryzen 9 7950X", "", {'Socket': 'AM5', 'Core': 16, 'Thread': 32, 'Frequenza (GHz)': 4.5, 'TDP': 170}),
    ("GPU", "NVIDIA", "GeForce GTX 1050 Ti 4 GB", "", {'VRAM (GB)': 4, 'Chipset': 'GP107', 'Tipo memoria': 'GDDR5', 'Interfaccia': 'PCIe 3.0 x16', 'TDP': 75}),
    ("GPU", "NVIDIA", "GeForce GTX 1650 4 GB", "", {'VRAM (GB)': 4, 'Chipset': 'TU117', 'Tipo memoria': 'GDDR5', 'Interfaccia': 'PCIe 3.0 x16', 'TDP': 75}),
    ("GPU", "NVIDIA", "GeForce RTX 2060 6 GB", "", {'VRAM (GB)': 6, 'Chipset': 'TU106', 'Tipo memoria': 'GDDR6', 'Interfaccia': 'PCIe 3.0 x16', 'TDP': 160}),
    ("GPU", "NVIDIA", "GeForce RTX 2070 Super 8 GB", "", {'VRAM (GB)': 8, 'Chipset': 'TU104', 'Tipo memoria': 'GDDR6', 'Interfaccia': 'PCIe 3.0 x16', 'TDP': 215}),
    ("GPU", "NVIDIA", "GeForce RTX 3070 Ti 8 GB", "", {'VRAM (GB)': 8, 'Chipset': 'GA104', 'Tipo memoria': 'GDDR6X', 'Interfaccia': 'PCIe 4.0 x16', 'TDP': 290}),
    ("GPU", "NVIDIA", "GeForce RTX 3080 Ti 12 GB", "", {'VRAM (GB)': 12, 'Chipset': 'GA102', 'Tipo memoria': 'GDDR6X', 'Interfaccia': 'PCIe 4.0 x16', 'TDP': 350}),
    ("GPU", "NVIDIA", "GeForce RTX 3090 24 GB", "", {'VRAM (GB)': 24, 'Chipset': 'GA102', 'Tipo memoria': 'GDDR6X', 'Interfaccia': 'PCIe 4.0 x16', 'TDP': 350}),
    ("GPU", "AMD", "Radeon RX 5700 XT 8 GB", "", {'VRAM (GB)': 8, 'Chipset': 'Navi 10', 'Tipo memoria': 'GDDR6', 'Interfaccia': 'PCIe 4.0 x16', 'TDP': 225}),
    ("GPU", "AMD", "Radeon RX 6650 XT 8 GB", "", {'VRAM (GB)': 8, 'Chipset': 'Navi 23', 'Tipo memoria': 'GDDR6', 'Interfaccia': 'PCIe 4.0 x8', 'TDP': 180}),
    ("GPU", "AMD", "Radeon RX 6800 XT 16 GB", "", {'VRAM (GB)': 16, 'Chipset': 'Navi 21', 'Tipo memoria': 'GDDR6', 'Interfaccia': 'PCIe 4.0 x16', 'TDP': 300}),
    ("GPU", "Intel", "Arc A750 8 GB", "", {'VRAM (GB)': 8, 'Chipset': 'ACM-G10', 'Tipo memoria': 'GDDR6', 'Interfaccia': 'PCIe 4.0 x16', 'TDP': 225}),
    ("GPU", "Intel", "Arc B580 12 GB", "", {'VRAM (GB)': 12, 'Chipset': 'BMG-G21', 'Tipo memoria': 'GDDR6', 'Interfaccia': 'PCIe 4.0 x8', 'TDP': 190}),
    ("Case", "Fractal Design", "Pop Air", "", {'Formato': 'Mid tower ATX'}),
    ("Case", "NZXT", "H5 Flow", "", {'Formato': 'Mid tower ATX'}),
    ("Case", "Corsair", "4000D Airflow", "", {'Formato': 'Mid tower ATX'}),
    ("Case", "Cooler Master", "MasterBox Q300L", "", {'Formato': 'Micro-ATX'}),
    ("Periferica", "Logitech", "MX Master 3S", "", {'Tipo': 'Mouse', 'Connessione': 'Bluetooth / Bolt'}),
    ("Periferica", "Logitech", "G502 HERO", "", {'Tipo': 'Mouse', 'Connessione': 'USB'}),
    ("Periferica", "Logitech", "K120", "", {'Tipo': 'Tastiera', 'Connessione': 'USB'}),
    ("Periferica", "Logitech", "MK270", "", {'Tipo': 'Tastiera e mouse', 'Connessione': 'Wireless USB'}),
    ("Cavo", "Generico", "HDMI 2.0 HDMI–HDMI 1 m", "", {'Tipo': 'HDMI', 'Connettore A': 'HDMI', 'Connettore B': 'HDMI', 'Lunghezza (m)': 1, 'Standard/versione': '2.0'}),
    ("Cavo", "Generico", "HDMI 2.0 HDMI–HDMI 2 m", "", {'Tipo': 'HDMI', 'Connettore A': 'HDMI', 'Connettore B': 'HDMI', 'Lunghezza (m)': 2, 'Standard/versione': '2.0'}),
    ("Cavo", "Generico", "HDMI 2.0 HDMI–HDMI 3 m", "", {'Tipo': 'HDMI', 'Connettore A': 'HDMI', 'Connettore B': 'HDMI', 'Lunghezza (m)': 3, 'Standard/versione': '2.0'}),
    ("Cavo", "Generico", "HDMI 2.0 HDMI–HDMI 5 m", "", {'Tipo': 'HDMI', 'Connettore A': 'HDMI', 'Connettore B': 'HDMI', 'Lunghezza (m)': 5, 'Standard/versione': '2.0'}),
    ("Cavo", "Generico", "HDMI 2.1 HDMI–HDMI 1 m", "", {'Tipo': 'HDMI', 'Connettore A': 'HDMI', 'Connettore B': 'HDMI', 'Lunghezza (m)': 1, 'Standard/versione': '2.1'}),
    ("Cavo", "Generico", "HDMI 2.1 HDMI–HDMI 2 m", "", {'Tipo': 'HDMI', 'Connettore A': 'HDMI', 'Connettore B': 'HDMI', 'Lunghezza (m)': 2, 'Standard/versione': '2.1'}),
    ("Cavo", "Generico", "HDMI 2.1 HDMI–HDMI 3 m", "", {'Tipo': 'HDMI', 'Connettore A': 'HDMI', 'Connettore B': 'HDMI', 'Lunghezza (m)': 3, 'Standard/versione': '2.1'}),
    ("Cavo", "Generico", "DisplayPort 1.4 DisplayPort–DisplayPort 1 m", "", {'Tipo': 'DisplayPort', 'Connettore A': 'DisplayPort', 'Connettore B': 'DisplayPort', 'Lunghezza (m)': 1, 'Standard/versione': '1.4'}),
    ("Cavo", "Generico", "DisplayPort 1.4 DisplayPort–DisplayPort 2 m", "", {'Tipo': 'DisplayPort', 'Connettore A': 'DisplayPort', 'Connettore B': 'DisplayPort', 'Lunghezza (m)': 2, 'Standard/versione': '1.4'}),
    ("Cavo", "Generico", "DisplayPort 1.4 DisplayPort–DisplayPort 3 m", "", {'Tipo': 'DisplayPort', 'Connettore A': 'DisplayPort', 'Connettore B': 'DisplayPort', 'Lunghezza (m)': 3, 'Standard/versione': '1.4'}),
    ("Cavo", "Generico", "USB-C USB 3.2 USB-C–USB-C 0,5 m", "", {'Tipo': 'USB-C', 'Connettore A': 'USB-C', 'Connettore B': 'USB-C', 'Lunghezza (m)': 0.5, 'Standard/versione': 'USB 3.2'}),
    ("Cavo", "Generico", "USB-C USB 3.2 USB-C–USB-C 1 m", "", {'Tipo': 'USB-C', 'Connettore A': 'USB-C', 'Connettore B': 'USB-C', 'Lunghezza (m)': 1, 'Standard/versione': 'USB 3.2'}),
    ("Cavo", "Generico", "USB-C USB 3.2 USB-C–USB-C 2 m", "", {'Tipo': 'USB-C', 'Connettore A': 'USB-C', 'Connettore B': 'USB-C', 'Lunghezza (m)': 2, 'Standard/versione': 'USB 3.2'}),
    ("Cavo", "Generico", "USB-A USB 3.0 USB-A–USB-C 1 m", "", {'Tipo': 'USB-A', 'Connettore A': 'USB-A', 'Connettore B': 'USB-C', 'Lunghezza (m)': 1, 'Standard/versione': 'USB 3.0'}),
    ("Cavo", "Generico", "USB-A USB 3.0 USB-A–USB-C 2 m", "", {'Tipo': 'USB-A', 'Connettore A': 'USB-A', 'Connettore B': 'USB-C', 'Lunghezza (m)': 2, 'Standard/versione': 'USB 3.0'}),
    ("Cavo", "Generico", "Ethernet Cat 6 RJ45–RJ45 0,5 m", "", {'Tipo': 'Ethernet', 'Connettore A': 'RJ45', 'Connettore B': 'RJ45', 'Lunghezza (m)': 0.5, 'Standard/versione': 'Cat 6'}),
    ("Cavo", "Generico", "Ethernet Cat 6 RJ45–RJ45 1 m", "", {'Tipo': 'Ethernet', 'Connettore A': 'RJ45', 'Connettore B': 'RJ45', 'Lunghezza (m)': 1, 'Standard/versione': 'Cat 6'}),
    ("Cavo", "Generico", "Ethernet Cat 6 RJ45–RJ45 2 m", "", {'Tipo': 'Ethernet', 'Connettore A': 'RJ45', 'Connettore B': 'RJ45', 'Lunghezza (m)': 2, 'Standard/versione': 'Cat 6'}),
    ("Cavo", "Generico", "Ethernet Cat 6 RJ45–RJ45 3 m", "", {'Tipo': 'Ethernet', 'Connettore A': 'RJ45', 'Connettore B': 'RJ45', 'Lunghezza (m)': 3, 'Standard/versione': 'Cat 6'}),
    ("Cavo", "Generico", "Ethernet Cat 6 RJ45–RJ45 5 m", "", {'Tipo': 'Ethernet', 'Connettore A': 'RJ45', 'Connettore B': 'RJ45', 'Lunghezza (m)': 5, 'Standard/versione': 'Cat 6'}),
    ("Cavo", "Generico", "Ethernet Cat 6 RJ45–RJ45 10 m", "", {'Tipo': 'Ethernet', 'Connettore A': 'RJ45', 'Connettore B': 'RJ45', 'Lunghezza (m)': 10, 'Standard/versione': 'Cat 6'}),
    ("Cavo", "Generico", "Ethernet Cat 6a RJ45–RJ45 1 m", "", {'Tipo': 'Ethernet', 'Connettore A': 'RJ45', 'Connettore B': 'RJ45', 'Lunghezza (m)': 1, 'Standard/versione': 'Cat 6a'}),
    ("Cavo", "Generico", "Ethernet Cat 6a RJ45–RJ45 2 m", "", {'Tipo': 'Ethernet', 'Connettore A': 'RJ45', 'Connettore B': 'RJ45', 'Lunghezza (m)': 2, 'Standard/versione': 'Cat 6a'}),
    ("Cavo", "Generico", "Ethernet Cat 6a RJ45–RJ45 5 m", "", {'Tipo': 'Ethernet', 'Connettore A': 'RJ45', 'Connettore B': 'RJ45', 'Lunghezza (m)': 5, 'Standard/versione': 'Cat 6a'}),
    ("Cavo", "Generico", "SATA SATA III SATA–SATA 0,5 m", "", {'Tipo': 'SATA', 'Connettore A': 'SATA', 'Connettore B': 'SATA', 'Lunghezza (m)': 0.5, 'Standard/versione': 'SATA III'}),
    ("Cavo", "Generico", "Alimentazione Cavo alimentazione PC Schuko–IEC C13 1,5 m", "", {'Tipo': 'Alimentazione', 'Connettore A': 'Schuko', 'Connettore B': 'IEC C13', 'Lunghezza (m)': 1.5, 'Standard/versione': 'Cavo alimentazione PC'}),
    ("Cavo", "Generico", "PCIe power PCIe 8 pin–8 pin (6+2) 0,6 m", "", {'Tipo': 'PCIe power', 'Connettore A': '8 pin', 'Connettore B': '8 pin (6+2)', 'Lunghezza (m)': 0.6, 'Standard/versione': 'PCIe'}),
    ("Cavo", "Generico", "PCIe power PCIe 5.0 12VHPWR–12VHPWR 0,6 m", "", {'Tipo': 'PCIe power', 'Connettore A': '12VHPWR', 'Connettore B': '12VHPWR', 'Lunghezza (m)': 0.6, 'Standard/versione': 'PCIe 5.0'}),
    ("Cavo", "Generico", "Audio Stereo Jack 3,5 mm–Jack 3,5 mm 1,5 m", "", {'Tipo': 'Audio', 'Connettore A': 'Jack 3,5 mm', 'Connettore B': 'Jack 3,5 mm', 'Lunghezza (m)': 1.5, 'Standard/versione': 'Stereo'}),
]


@dataclass
class Preset:
    id: str
    category: str
    manufacturer: str
    line: str
    part: str
    name: str
    attributes: dict = field(default_factory=dict)
    guessed: bool = False  # True = ricavato dalla sigla, non dall'elenco
    tracking: str = "serial"  # "quantity" per gli articoli a scorta (cavi)

    @property
    def label(self) -> str:
        return " · ".join(x for x in [self.name, self.part] if x)

    def as_dict(self) -> dict:
        return {"id": self.id, "category": self.category, "manufacturer": self.manufacturer, "line": self.line,
                "part": self.part, "name": self.name, "label": self.label, "attributes": self.attributes,
                "guessed": self.guessed, "tracking": self.tracking}


def _gb(value: float) -> str:
    return f"{int(value * 1024)} MB" if value < 1 else f"{value:g} GB"


def ram_type_choice(gen: str, form: str) -> str:
    """Valore del campo "Tipo" della categoria RAM (es. "DDR4" o "SO-DIMM DDR4")."""
    return f"SO-DIMM {gen}" if form == "SO-DIMM" else gen


def _ram_preset(brand, line, part, gen, form, gb, modules, speed, cl, volt, guessed=False) -> Preset:
    gb = int(gb) if float(gb).is_integer() else gb
    kit = f" (kit {modules} × {_gb(gb / modules)})" if modules and modules > 1 else ""
    name = f"RAM {gen} {_gb(gb)} {speed}{' SO-DIMM' if form == 'SO-DIMM' else ''} {brand}{(' ' + line) if line else ''}{kit}"
    attrs = {"Capacita (GB)": gb, "Tipo": ram_type_choice(gen, form), "Velocita (MHz)": speed, "Form factor": form}
    if cl:
        attrs["Latenza (CL)"] = cl
    if volt:
        attrs["Tensione (V)"] = volt
    if modules and modules > 1:
        attrs["Moduli"] = modules
    return Preset(_slug(part or name), "RAM", brand, line, part, " ".join(name.split()), attrs, guessed)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _build() -> list[Preset]:
    out = [_ram_preset(*row) for row in RAM]
    for cat, brand, title, part, attrs in OTHER:
        generic = brand == "Generico"
        name = f"{cat} {title}" if generic else f"{cat} {brand} {title}"
        out.append(Preset(_slug(part or f"{cat}-{brand}-{title}"), cat, "" if generic else brand, "", part, name,
                          dict(attrs), tracking="quantity" if cat == "Cavo" else "serial"))
    return out


PRESETS: list[Preset] = _build()
_BY_ID = {p.id: p for p in PRESETS}
_BY_PART = {re.sub(r"[^A-Z0-9]", "", p.part.upper()): p for p in PRESETS if p.part}


def get(preset_id: str) -> Preset | None:
    return _BY_ID.get(preset_id or "")


def search(q: str, limit: int = 30) -> list[Preset]:
    words = [w for w in re.split(r"\s+", (q or "").lower()) if w]
    if not words:
        return PRESETS[:limit]
    keys = [re.sub(r"[^a-z0-9]", "", w) for w in words]
    hits = []
    for p in PRESETS:
        text = " ".join([p.name, p.manufacturer, p.line, p.category]).lower().replace("-", "").replace(".", "")
        tokens = re.findall(r"[a-z0-9]+", text)
        part = re.sub(r"[^a-z0-9]", "", p.part.lower())
        # ogni parola deve iniziare una parola del nome (ddr5 non trova "ddr 512 mb") o stare nella sigla;
        # le parole uguali contano di più ("2 m" mette prima il cavo da 2 m di quello da 1 m versione 2.0)
        if all(k and (any(t.startswith(k) for t in tokens) or (len(k) >= 3 and k in part)) for k in keys):
            score = sum(2 if (k in tokens or k == part) else 1 for k in keys)
            hits.append((-score, len(hits), p))
    return [p for _, _, p in sorted(hits)][:limit]


# ---------------------------------------------------------------------------
# Riconoscimento dalle sigle (part number) delle RAM
# ---------------------------------------------------------------------------
_KVR_SPEED = {"13": 1333, "16": 1600, "18": 1866, "21": 2133, "24": 2400, "26": 2666, "29": 2933, "32": 3200}


def _speed(code: str) -> int:
    """Velocità dalle due cifre delle sigle: 26 -> 2666, 32 -> 3200, 52 -> 5200."""
    return _KVR_SPEED.get(code, int(code) * 100)


def _decode_ram(part: str) -> Preset | None:
    p = part.upper()
    # Kingston ValueRAM DDR3/DDR4 recenti: KVR26N19S8/8, KVR16LS11/8
    m = re.fullmatch(r"KVR(\d{2})(L?)([NS])(\d{1,2})(?:[SD]\d)?/(\d+)G?", p)
    if m and m.group(1) in _KVR_SPEED:
        speed, cl = _KVR_SPEED[m.group(1)], int(m.group(4))
        gen = "DDR4" if speed >= 2133 and cl >= 15 else "DDR3"
        return _ram_preset("Kingston", "ValueRAM", part, gen, "SO-DIMM" if m.group(3) == "S" else "DIMM",
                           float(m.group(5)), 1, speed, cl, 1.35 if m.group(2) else (1.2 if gen == "DDR4" else 1.5), True)
    # Kingston ValueRAM DDR2/DDR3 vecchie: KVR800D2N6/2G, KVR1333D3S9/4G
    m = re.fullmatch(r"KVR(\d{3,4})D([23])([NSE])(\d+)/(\d+)G", p)
    if m:
        gen = "DDR" + m.group(2)
        return _ram_preset("Kingston", "ValueRAM", part, gen, "SO-DIMM" if m.group(3) == "S" else "DIMM",
                           float(m.group(5)), 1, int(m.group(1)), int(m.group(4)), 1.8 if gen == "DDR2" else 1.5, True)
    # Kingston ValueRAM DDR1: KVR400X64C3A/512
    m = re.fullmatch(r"KVR(\d{3})X64(S?)C(\d+)A?/(\d+)(G?)", p)
    if m:
        gb = float(m.group(4)) if m.group(5) else float(m.group(4)) / 1024
        return _ram_preset("Kingston", "ValueRAM", part, "DDR", "SO-DIMM" if m.group(2) else "DIMM", gb, 1,
                           int(m.group(1)), int(m.group(3)[:1]) if len(m.group(3)) > 1 else int(m.group(3)), 2.6, True)
    # Kingston ValueRAM DDR5: KVR48U40BS8-16
    m = re.fullmatch(r"KVR(\d{2})([US])(\d{2})B[SD]\d-(\d+)", p)
    if m:
        return _ram_preset("Kingston", "ValueRAM", part, "DDR5", "SO-DIMM" if m.group(2) == "S" else "DIMM",
                           float(m.group(4)), 1, int(m.group(1)) * 100, int(m.group(3)), 1.1, True)
    # Kingston FURY e HyperX: KF432C16BB/16, KF552C40BBK2-32, HX426C16FB3/16, KF432S20IB/16
    m = re.fullmatch(r"(KF|HX)([345])(\d{2})([CS])(\d{2})[A-Z0-9]*?(?:K(\d))?[/-](\d+)G?", p)
    if m:
        gen = "DDR" + m.group(2)
        return _ram_preset("Kingston", "FURY" if m.group(1) == "KF" else "HyperX", part, gen,
                           "SO-DIMM" if m.group(4) == "S" else "DIMM", float(m.group(7)), int(m.group(6) or 1),
                           _speed(m.group(3)), int(m.group(5)), None, True)
    # Corsair: CMK16GX4M2B3200C16, CMSX8GX4M1A2666C18, CMK32GX5M2B5600C36
    m = re.fullmatch(r"CM([A-Z]{1,3})(\d+)GX([345])M(\d)[A-Z](\d{4})C(\d{1,2})[A-Z0-9]*", p)
    if m:
        form = "SO-DIMM" if m.group(1).startswith("S") else "DIMM"
        return _ram_preset("Corsair", "", part, "DDR" + m.group(3), form, float(m.group(2)), int(m.group(4)),
                           int(m.group(5)), int(m.group(6)), None, True)
    # Crucial Ballistix: BL8G32C16U4B
    m = re.fullmatch(r"BL(\d+)G(\d{2})C(\d{2})U4[A-Z]", p)
    if m:
        return _ram_preset("Crucial", "Ballistix", part, "DDR4", "DIMM", float(m.group(1)), 1, _speed(m.group(2)),
                           int(m.group(3)), 1.35, True)
    # Crucial DDR5: CT16G48C40U5
    m = re.fullmatch(r"CT(\d+)G(\d{2})C(\d{2})([US])5", p)
    if m:
        return _ram_preset("Crucial", "", part, "DDR5", "SO-DIMM" if m.group(4) == "S" else "DIMM",
                           float(m.group(1)), 1, int(m.group(2)) * 100, int(m.group(3)), 1.1, True)
    # Crucial DDR4/DDR3: CT8G4DFS832A, CT16G4SFRA32A
    m = re.fullmatch(r"CT(\d+)G([34])([DS])F[A-Z0-9]*?(\d{2})A", p)
    if m:
        speed = {"24": 2400, "26": 2666, "29": 2933, "32": 3200, "16": 1600, "13": 1333}.get(m.group(4))
        if speed:
            return _ram_preset("Crucial", "", part, "DDR" + m.group(2), "SO-DIMM" if m.group(3) == "S" else "DIMM",
                               float(m.group(1)), 1, speed, None, None, True)
    # G.Skill: F4-3200C16D-16GVKB, F5-6000J3636F16GX2-TZ5RK
    m = re.fullmatch(r"F([345])-(\d{4})[CJ](\d{2})\d*([SDQ]|F(\d+)GX(\d))-?(?:(\d+)G)?[A-Z0-9-]*", p)
    if m:
        modules = {"S": 1, "D": 2, "Q": 4}.get(m.group(4)[:1], int(m.group(6) or 1))
        total = float(m.group(5)) * modules if m.group(5) else float(m.group(7) or 0)
        if total:
            return _ram_preset("G.Skill", "", part, "DDR" + m.group(1), "DIMM", total, modules,
                               int(m.group(2)), int(m.group(3)), None, True)
    # Samsung e SK Hynix: generazione, formato e velocità dal codice
    m = re.fullmatch(r"M(378|471|323|425)([ABR])[0-9A-Z]+-([A-Z0-9]{3})", p)
    if m:
        gen = {"A": "DDR4", "B": "DDR3", "R": "DDR5"}[m.group(2)]
        speed = {"CK0": 1600, "YK0": 1600, "CH9": 1333, "CPB": 2133, "CRC": 2400, "CTD": 2666, "CVF": 2933,
                 "CWE": 3200, "CQK": 4800, "CWM": 5600}.get(m.group(3))
        if speed:
            form = "SO-DIMM" if m.group(1) in ("471", "425") else "DIMM"
            p_ = _ram_preset("Samsung", "", part, gen, form, 0, 1, speed, None, None, True)
            p_.attributes.pop("Capacita (GB)", None)
            p_.name = f"RAM {gen} {speed}{' SO-DIMM' if form == 'SO-DIMM' else ''} Samsung"
            return p_
    m = re.fullmatch(r"(HMT|HMA|HMCG)\d[0-9A-Z]*?([US])6[0-9A-Z]*-([A-Z]{2})", p)
    if m:
        gen = {"HMT": "DDR3", "HMA": "DDR4", "HMCG": "DDR5"}[m.group(1)]
        speed = {"PB": 1600, "TF": 2133, "UH": 2400, "VK": 2666, "WM": 2933, "XN": 3200}.get(m.group(3))
        if speed:
            form = "SO-DIMM" if m.group(2) == "S" else "DIMM"
            p_ = _ram_preset("SK Hynix", "", part, gen, form, 0, 1, speed, None, None, True)
            p_.attributes.pop("Capacita (GB)", None)
            p_.name = f"RAM {gen} {speed}{' SO-DIMM' if form == 'SO-DIMM' else ''} SK Hynix"
            return p_
    return None


_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9/._-]{4,40}")


def recognize(value: str) -> Preset | None:
    """Modello da un codice letto (QR o codice a barre dell'etichetta) o scritto a mano.

    Il codice può contenere altro testo (seriale, lotto, URL): si prova ogni parola.
    """
    text = (value or "").strip()
    if not text:
        return None
    tokens = [text] + _TOKEN.findall(text)
    for tok in tokens:
        hit = _BY_PART.get(re.sub(r"[^A-Z0-9]", "", tok.upper()))
        if hit:
            return hit
    for tok in tokens:
        decoded = _decode_ram(tok.strip().strip(".,;"))
        if decoded:
            return decoded
    return None


def auto_tags(category: str, manufacturer: str, attributes: dict | None) -> list[str]:
    """Tag ricavati dalle specifiche (categoria, marca, tipo, capacità, velocità, formato...)."""
    attrs = attributes or {}
    tags: list[str] = []

    def add(value):
        text = " ".join(str(value or "").split()).lower()[:60]
        if text and text not in tags:
            tags.append(text)

    add(category)
    add(manufacturer)
    tipo = str(attrs.get("Tipo") or "")
    for part in tipo.split():
        add(part)
    for key, suffix in (("Capacita (GB)", "gb"), ("VRAM (GB)", "gb vram")):
        num = attrs.get(key)
        if isinstance(num, (int, float)) and num:
            add(f"{int(num * 1024)}mb" if num < 1 else f"{num:g}{suffix}")
    speed = attrs.get("Velocita (MHz)")
    if isinstance(speed, (int, float)) and speed:
        add(f"{speed:g}")
    for key in ("Form factor", "Interfaccia", "Chipset", "Tipo memoria", "Socket", "Certificazione"):
        add(attrs.get(key))
    return tags
