000100 IDENTIFICATION DIVISION.                                         YY/MM/DD
000200 PROGRAM-ID.    LRCALC.                                           YY/MM/DD
000300                                                                  YY/MM/DD
000400 AUTHOR.        YOUR NAME.                                        YY/MM/DD
000500 DATE-WRITTEN.  YY/MM/DD                                          YY/MM/DD
000600     -REVISED:  YY/MM/DD.                                         YY/MM/DD
000700                                                                  YY/MM/DD
000800 ENVIRONMENT DIVISION.                                            YY/MM/DD
000900                                                                  YY/MM/DD
001000 CONFIGURATION SECTION.                                           YY/MM/DD
001100 SOURCE-COMPUTER. PORTABLE.                                       YY/MM/DD
001200 OBJECT-COMPUTER. PORTABLE.                                       YY/MM/DD
001300                                                                  YY/MM/DD
001400 DATA DIVISION.                                                   YY/MM/DD
001500                                                                  YY/MM/DD
001600 WORKING-STORAGE SECTION.                                         YY/MM/DD
001700                                                                  YY/MM/DD
001800*DIALOG DATA AND INTERPRETER.                                     YY/MM/DD
001900 COPY LRCALCD.                                                    YY/MM/DD
002000                                                                  YY/MM/DD
002100*******************   INITIALISE THE PROGRAM   *******************YY/MM/DD
002200                                                                  YY/MM/DD
002300 INITIALISE-THE-PROGRAM.                                          YY/MM/DD
002400     MOVE OK-EVENT TO THE-NEXT-EVENT                              YY/MM/DD
002500     .                                                            YY/MM/DD
002600                                                                  YY/MM/DD
002700*********************   GET EXTERNAL EVENT   *********************YY/MM/DD
002800                                                                  YY/MM/DD
002900 GET-EXTERNAL-EVENT.                                              YY/MM/DD
003000     EXIT                                                         YY/MM/DD
003100     .                                                            YY/MM/DD
003200                                                                  YY/MM/DD
003300********************   TERMINATE THE PROGRAM   *******************YY/MM/DD
003400                                                                  YY/MM/DD
003500 TERMINATE-THE-PROGRAM.                                           YY/MM/DD
003600     MOVE TERMINATE-EVENT TO THE-NEXT-EVENT                       YY/MM/DD
003700     .                                                            YY/MM/DD
000100                                                                  YY/MM/DD
000200*********************   ALLOW SIGNED NUMBER   ********************YY/MM/DD
000300                                                                  YY/MM/DD
000400 ALLOW-SIGNED-NUMBER.                                             YY/MM/DD
000500     EXIT                                                         YY/MM/DD
000600     .                                                            YY/MM/DD
000700                                                                  YY/MM/DD
000800***********************   GET NEXT TOKEN   ***********************YY/MM/DD
000900                                                                  YY/MM/DD
001000 GET-NEXT-TOKEN.                                                  YY/MM/DD
001100     EXIT                                                         YY/MM/DD
001200     .                                                            YY/MM/DD
001300                                                                  YY/MM/DD
001400********************   SIGNAL INVALID TOKEN   ********************YY/MM/DD
001500                                                                  YY/MM/DD
001600 SIGNAL-INVALID-TOKEN.                                            YY/MM/DD
001700     EXIT                                                         YY/MM/DD
001800     .                                                            YY/MM/DD
001900                                                                  YY/MM/DD
002000********************   SIGNAL TOKEN MISSING   ********************YY/MM/DD
002100                                                                  YY/MM/DD
002200 SIGNAL-TOKEN-MISSING.                                            YY/MM/DD
002300     EXIT                                                         YY/MM/DD
002400     .                                                            YY/MM/DD
002500                                                                  YY/MM/DD
002600**********************   STACK THE NUMBER   **********************YY/MM/DD
002700                                                                  YY/MM/DD
002800 STACK-THE-NUMBER.                                                YY/MM/DD
002900     EXIT                                                         YY/MM/DD
003000     .                                                            YY/MM/DD
003100                                                                  YY/MM/DD
003200*********************   STACK THE OPERATOR   *********************YY/MM/DD
003300                                                                  YY/MM/DD
003400 STACK-THE-OPERATOR.                                              YY/MM/DD
003500     EXIT                                                         YY/MM/DD
003600     .                                                            YY/MM/DD
003700                                                                  YY/MM/DD
003800********************   UNSTACK ALL OPERATORS   *******************YY/MM/DD
003900                                                                  YY/MM/DD
004000 UNSTACK-ALL-OPERATORS.                                           YY/MM/DD
004100     EXIT                                                         YY/MM/DD
004200     .                                                            YY/MM/DD
004300                                                                  YY/MM/DD
004400********************   UNSTACK GE OPERATORS   ********************YY/MM/DD
004500                                                                  YY/MM/DD
004600 UNSTACK-GE-OPERATORS.                                            YY/MM/DD
004700     EXIT                                                         YY/MM/DD
004800     .                                                            YY/MM/DD
004900                                                                  YY/MM/DD
005000*********************   UNSTACK IF END MARK   ********************YY/MM/DD
005100                                                                  YY/MM/DD
005200 UNSTACK-IF-END-MARK.                                             YY/MM/DD
005300     EXIT                                                         YY/MM/DD
005400     .                                                            YY/MM/DD
005500                                                                  YY/MM/DD
005600*********************   UNSTACK IF LEFT PAR   ********************YY/MM/DD
005700                                                                  YY/MM/DD
005800 UNSTACK-IF-LEFT-PAR.                                             YY/MM/DD
005900     EXIT                                                         YY/MM/DD
006000     .                                                            YY/MM/DD
