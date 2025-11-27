import logging
import os
from typing import Annotated, Optional

import vtk
import ctk
import qt
import slicer
from slicer.i18n import tr as _
from slicer.i18n import translate
from slicer.ScriptedLoadableModule import *
from slicer.util import VTKObservationMixin
from slicer.parameterNodeWrapper import (
    parameterNodeWrapper,
    WithinRange,
)

from slicer import vtkMRMLScalarVolumeNode
import SimpleITK as sitk
import sitkUtils
import SegmentStatistics

#
# ImageProcessor
#


class ImageProcessor(ScriptedLoadableModule):
    """Uses ScriptedLoadableModule base class, available at:
    https://github.com/Slicer/Slicer/blob/main/Base/Python/slicer/ScriptedLoadableModule.py
    """

    def __init__(self, parent):
        ScriptedLoadableModule.__init__(self, parent)
        self.parent.title = _("Обработка изображений")  # TODO: make this more human readable by adding spaces
        # TODO: set categories (folders where the module shows up in the module selector)
        self.parent.categories = [translate("qSlicerAbstractCoreModule", "МИРЭА")]
        self.parent.dependencies = []  # TODO: add here list of module names that this module requires
        self.parent.contributors = ["John Doe (AnyWare Corp.)"]  # TODO: replace with "Firstname Lastname (Organization)"
        # TODO: update with short description of the module and a link to online module documentation
        # _() function marks text as translatable to other languages
        self.parent.helpText = _("""
This is an example of scripted loadable module bundled in an extension.
See more information in <a href="https://github.com/organization/projectname#ImageProcessor">module documentation</a>.
""")
        # TODO: replace with organization, grant and thanks
        self.parent.acknowledgementText = _("""
This file was originally developed by Jean-Christophe Fillion-Robin, Kitware Inc., Andras Lasso, PerkLab,
and Steve Pieper, Isomics, Inc. and was partially funded by NIH grant 3P41RR013218-12S1.
""")

        # Additional initialization step after application startup is complete
        slicer.app.connect("startupCompleted()", registerSampleData)


#
# Register sample data sets in Sample Data module
#


def registerSampleData():
    """Add data sets to Sample Data module."""
    # It is always recommended to provide sample data for users to make it easy to try the module,
    # but if no sample data is available then this method (and associated startupCompeted signal connection) can be removed.

    import SampleData

    iconsPath = os.path.join(os.path.dirname(__file__), "Resources/Icons")

    # To ensure that the source code repository remains small (can be downloaded and installed quickly)
    # it is recommended to store data sets that are larger than a few MB in a Github release.

    # ImageProcessor1
    SampleData.SampleDataLogic.registerCustomSampleDataSource(
        # Category and sample name displayed in Sample Data module
        category="ImageProcessor",
        sampleName="ImageProcessor1",
        # Thumbnail should have size of approximately 260x280 pixels and stored in Resources/Icons folder.
        # It can be created by Screen Capture module, "Capture all views" option enabled, "Number of images" set to "Single".
        thumbnailFileName=os.path.join(iconsPath, "ImageProcessor1.png"),
        # Download URL and target file name
        uris="https://github.com/Slicer/SlicerTestingData/releases/download/SHA256/998cb522173839c78657f4bc0ea907cea09fd04e44601f17c82ea27927937b95",
        fileNames="ImageProcessor1.nrrd",
        # Checksum to ensure file integrity. Can be computed by this command:
        #  import hashlib; print(hashlib.sha256(open(filename, "rb").read()).hexdigest())
        checksums="SHA256:998cb522173839c78657f4bc0ea907cea09fd04e44601f17c82ea27927937b95",
        # This node name will be used when the data set is loaded
        nodeNames="ImageProcessor1",
    )

    # ImageProcessor2
    SampleData.SampleDataLogic.registerCustomSampleDataSource(
        # Category and sample name displayed in Sample Data module
        category="ImageProcessor",
        sampleName="ImageProcessor2",
        thumbnailFileName=os.path.join(iconsPath, "ImageProcessor2.png"),
        # Download URL and target file name
        uris="https://github.com/Slicer/SlicerTestingData/releases/download/SHA256/1a64f3f422eb3d1c9b093d1a18da354b13bcf307907c66317e2463ee530b7a97",
        fileNames="ImageProcessor2.nrrd",
        checksums="SHA256:1a64f3f422eb3d1c9b093d1a18da354b13bcf307907c66317e2463ee530b7a97",
        # This node name will be used when the data set is loaded
        nodeNames="ImageProcessor2",
    )


#
# ImageProcessorParameterNode
#


@parameterNodeWrapper
class ImageProcessorParameterNode:
    """
    The parameters needed by module.

    inputVolume - The volume to threshold.
    imageThreshold - The value at which to threshold the input volume.
    invertThreshold - If true, will invert the threshold.
    thresholdedVolume - The output volume that will contain the thresholded volume.
    invertedVolume - The output volume that will contain the inverted thresholded volume.
    """

    inputVolume: vtkMRMLScalarVolumeNode
    imageThreshold: Annotated[float, WithinRange(-100, 500)] = 100
    invertThreshold: bool = False
    thresholdedVolume: vtkMRMLScalarVolumeNode
    invertedVolume: vtkMRMLScalarVolumeNode

#
# ImageProcessorWidget
#

class ImageProcessorWidget(ScriptedLoadableModuleWidget):
    """Этот класс отвечает за создание пользовательского интерфейса (UI) модуля."""

    def setup(self):
        """Этот метод вызывается один раз при создании виджета и строит весь UI."""
        ScriptedLoadableModuleWidget.setup(self)

        # Создаем экземпляр логики, чтобы виджет мог вызывать его методы
        self.logic = ImageProcessorLogic()
        # Переменная для хранения созданной сегментации
        self.segmentationNode = None

        # --- Секция 1: Входные данные и параметры ---
        self.inputsCollapsibleButton = ctk.ctkCollapsibleButton()
        self.inputsCollapsibleButton.text = "Входные данные и параметры"
        self.layout.addWidget(self.inputsCollapsibleButton)
        self.inputsFormLayout = qt.QFormLayout(self.inputsCollapsibleButton)

        # Селектор для выбора входного изображения
        self.inputSelector = slicer.qMRMLNodeComboBox()
        self.inputSelector.nodeTypes = ["vtkMRMLScalarVolumeNode"]
        self.inputSelector.setMRMLScene(slicer.mrmlScene)
        self.inputsFormLayout.addRow("Входное изображение: ", self.inputSelector)

        # Группа радиокнопок для выбора режима обработки
        self.processingModeGroup = qt.QGroupBox("Режим обработки")
        self.processingModeLayout = qt.QHBoxLayout(self.processingModeGroup)
        self.processVolumeRadioButton = qt.QRadioButton("Весь объем (3D)")
        self.processSliceRadioButton = qt.QRadioButton("Текущий срез (2D)")
        self.processVolumeRadioButton.setChecked(True) # Режим 3D по умолчанию
        self.processingModeLayout.addWidget(self.processVolumeRadioButton)
        self.processingModeLayout.addWidget(self.processSliceRadioButton)
        self.inputsFormLayout.addRow(self.processingModeGroup)

        # --- Секция 2: Предобработка ---
        self.preprocessingCollapsibleButton = ctk.ctkCollapsibleButton()
        self.preprocessingCollapsibleButton.text = "Предобработка"
        self.layout.addWidget(self.preprocessingCollapsibleButton)
        self.preprocessingFormLayout = qt.QFormLayout(self.preprocessingCollapsibleButton)
        
        self.medianFilterButton = qt.QPushButton("Применить медианный фильтр")
        self.medianFilterButton.toolTip = "Уменьшает шум на изображении."
        self.preprocessingFormLayout.addRow(self.medianFilterButton)

        # --- Секция 3: Сегментация ---
        self.segmentationCollapsibleButton = ctk.ctkCollapsibleButton()
        self.segmentationCollapsibleButton.text = "Сегментация"
        self.layout.addWidget(self.segmentationCollapsibleButton)
        self.segmentationFormLayout = qt.QFormLayout(self.segmentationCollapsibleButton)

        self.thresholdSlider = ctk.ctkSliderWidget()
        self.thresholdSlider.singleStep = 10
        self.thresholdSlider.minimum = -1024
        self.thresholdSlider.maximum = 3071
        self.thresholdSlider.value = 150 # Типичное значение для кости в КТ
        self.thresholdSlider.setToolTip("Выберите минимальное значение интенсивности для сегментации.")
        self.segmentationFormLayout.addRow("Порог интенсивности:", self.thresholdSlider)
        
        self.applyThresholdButton = qt.QPushButton("Выполнить пороговую сегментацию")
        self.segmentationFormLayout.addRow(self.applyThresholdButton)

        # --- Секция 4: Анализ ---
        self.analysisCollapsibleButton = ctk.ctkCollapsibleButton()
        self.analysisCollapsibleButton.text = "Анализ"
        self.layout.addWidget(self.analysisCollapsibleButton)
        self.analysisFormLayout = qt.QFormLayout(self.analysisCollapsibleButton)

        self.calculateVolumeButton = qt.QPushButton("Рассчитать объем")
        self.analysisFormLayout.addRow(self.calculateVolumeButton)
        
        self.resultLabel = qt.QLabel("Результат: N/A")
        self.analysisFormLayout.addRow(self.resultLabel)

        # --- Соединение сигналов и слотов (делаем UI интерактивным) ---
        self.inputSelector.currentNodeChanged.connect(self.onInputNodeChanged)
        self.medianFilterButton.connect('clicked(bool)', self.onMedianFilterButton)
        self.applyThresholdButton.connect('clicked(bool)', self.onApplyThresholdButton)
        self.calculateVolumeButton.connect('clicked(bool)', self.onCalculateVolumeButton)

        # Устанавливаем начальное состояние UI
        self.updateButtonsState()

        # Добавляем "распорку", чтобы интерфейс не растягивался
        self.layout.addStretch(1)

    def updateButtonsState(self):
        """Активирует или деактивирует кнопки в зависимости от наличия данных."""
        isVolumeSelected = self.inputSelector.currentNode() is not None
        self.medianFilterButton.enabled = isVolumeSelected
        self.applyThresholdButton.enabled = isVolumeSelected
        
        isSegmentationCreated = self.segmentationNode is not None
        self.calculateVolumeButton.enabled = isSegmentationCreated
        
        if not isSegmentationCreated:
             self.resultLabel.text = "Результат: N/A"

    def onInputNodeChanged(self, node):
        """Вызывается при изменении выбора во входном селекторе."""
        self.segmentationNode = None # Сбрасываем сегментацию при смене входного изображения
        self.updateButtonsState()

    def onMedianFilterButton(self):
        """Вызывается при нажатии кнопки фильтрации."""
        inputVolume = self.inputSelector.currentNode()
        processAs3D = self.processVolumeRadioButton.isChecked()
        self.logic.applyMedianFilter(inputVolume, processAs3D)

    def onApplyThresholdButton(self):
        """Вызывается при нажатии кнопки сегментации."""
        inputVolume = self.inputSelector.currentNode()
        threshold = self.thresholdSlider.value
        processAs3D = self.processVolumeRadioButton.isChecked()
        
        # Сохраняем результат в переменную класса для дальнейшего использования
        self.segmentationNode = self.logic.createThresholdSegmentation(inputVolume, threshold, processAs3D)
        self.updateButtonsState()

    def onCalculateVolumeButton(self):
        """Вызывается при нажатии кнопки расчета объема."""
        if not self.segmentationNode:
            self.resultLabel.text = "Ошибка: Сегментация не найдена!"
            return
            
        volume = self.logic.getSegmentVolume(self.segmentationNode)
        self.resultLabel.text = f"Объем сегмента: {volume:.2f} мм³"

#
# ImageProcessorLogic
#


class ImageProcessorLogic(ScriptedLoadableModuleLogic):
    """Этот класс содержит всю логику обработки изображений.
    Он не зависит от пользовательского интерфейса."""

    def applyMedianFilter(self, inputVolumeNode, processAs3D):
        """Применяет медианный фильтр в 2D или 3D режиме."""
        if not inputVolumeNode:
            print("Ошибка: Входное изображение не выбрано.")
            return None

        print(f"Применение медианного фильтра в режиме {'3D' if processAs3D else '2D'}...")
        
        # Конвертируем ноду Slicer в изображение SimpleITK
        inputImage = sitkUtils.PullVolumeFromSlicer(inputVolumeNode)
        
        if processAs3D:
            # --- 3D обработка ---
            medianFilter = sitk.MedianImageFilter()
            medianFilter.SetRadius((1, 1, 1)) # Радиус 1 воксель во всех направлениях
            outputImage = medianFilter.Execute(inputImage)
        else:
            # --- 2D обработка ---
            try:
                # 1. Получаем индекс текущего среза
                lm = slicer.app.layoutManager()
                redSliceWidget = lm.sliceWidget("Red")
                sliceLogic = redSliceWidget.sliceLogic()
                sliceOffset = sliceLogic.GetSliceOffset()
                # Преобразуем физическую координату в индекс вокселя
                sliceIndex = inputImage.TransformPhysicalPointToIndex([0, 0, sliceOffset])[2]

                # 2. Извлекаем 2D срез
                sliceExtractor = sitk.ExtractImageFilter()
                sliceExtractor.SetSize([inputImage.GetSize()[0], inputImage.GetSize()[1], 0])
                sliceExtractor.SetIndex([0, 0, sliceIndex])
                image2D = sliceExtractor.Execute(inputImage)

                # 3. Применяем 2D фильтр
                medianFilter = sitk.MedianImageFilter()
                medianFilter.SetRadius((2, 2)) # 2D радиус в пикселях
                filtered_slice = medianFilter.Execute(image2D)

                # 4. Вставляем обработанный срез обратно в 3D объем
                outputImage = sitk.Paste(inputImage, filtered_slice, filtered_slice.GetSize(), [0, 0, 0], [0, 0, sliceIndex])
            except Exception as e:
                print(f"Не удалось обработать 2D срез: {e}")
                return None

        # Создаем новую ноду для результата и загружаем в нее обработанное изображение
        outputVolumeNodeName = inputVolumeNode.GetName() + f"_Median_{'3D' if processAs3D else '2D'}"
        outputVolumeNode = slicer.mrmlScene.AddNewNodeByClass('vtkMRMLScalarVolumeNode', outputVolumeNodeName)
        sitkUtils.PushVolumeToSlicer(outputImage, outputVolumeNode)
        
        print("Фильтрация завершена.")
        return outputVolumeNode

    def createThresholdSegmentation(self, inputVolumeNode, thresholdValue, processAs3D):
        """Создает сегментацию по порогу в 2D или 3D режиме."""
        if not inputVolumeNode:
            return None
        print(f"Создание сегментации с порогом {thresholdValue} в режиме {'3D' if processAs3D else '2D'}...")
        
        # Создаем ноду сегментации и настраиваем ее
        segmentationNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode")
        segmentationNode.CreateDefaultDisplayNodes()
        segmentationNode.SetReferenceImageGeometryParameterFromVolumeNode(inputVolumeNode)
        segmentationNode.GetSegmentation().AddEmptySegment("Segment_Threshold")

        # Используем Segment Editor программно
        segmentEditorWidget = slicer.qMRMLSegmentEditorWidget()
        segmentEditorWidget.setMRMLScene(slicer.mrmlScene)
        segmentEditorNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentEditorNode")
        segmentEditorWidget.setMRMLSegmentEditorNode(segmentEditorNode)
        segmentEditorWidget.setSegmentationNode(segmentationNode)
        segmentEditorWidget.setSourceVolumeNode(inputVolumeNode)

        if not processAs3D:
            # --- Настройка маски для 2D режима: ограничиваем действие эффекта видимым срезом ---
            segmentEditorNode.SetMaskMode(slicer.vtkMRMLSegmentEditorNode.PaintToVisibleSlice)

        # Выбираем эффект "Threshold", устанавливаем параметры и применяем
        segmentEditorWidget.setActiveEffectByName("Threshold")
        effect = segmentEditorWidget.activeEffect()
        effect.setParameter("MinimumThreshold", str(thresholdValue))
        effect.self().onApply()

        # Важно! Сбрасываем маску после применения, чтобы не влиять на другие операции
        #segmentEditorNode.SetMaskMode(slicer.vtkMRMLSegmentEditorNode.PaintToMasterVolume)
        
        # Удаляем временную ноду редактора
        slicer.mrmlScene.RemoveNode(segmentEditorNode)
        print("Сегментация завершена.")
        return segmentationNode

    def getSegmentVolume(self, segmentationNode):
        """Вычисляет объем первого сегмента в ноде сегментации."""
        if not segmentationNode or segmentationNode.GetSegmentation().GetNumberOfSegments() == 0:
            print("Ошибка: Нода сегментации недействительна или пуста.")
            return 0.0

        print("Начало расчета статистики...")
        
        segStatLogic = SegmentStatistics.SegmentStatisticsLogic()
        segStatLogic.getParameterNode().SetParameter("Segmentation", segmentationNode.GetID())
        
        # Вычисляем статистику
        segStatLogic.computeStatistics()
        
        # Получаем ID первого сегмента
        segmentID = segmentationNode.GetSegmentation().GetNthSegmentID(0)
        
        # Получаем объем в мм^3
        volume_mm3 = segStatLogic.getStatisticsValueAsString(segmentID, "LabelmapSegmentStatisticsPlugin.volume_mm3")
            
        print(f"Расчет завершен. Объем для сегмента {segmentID}: {volume_mm3} мм³")
        return float(volume_mm3) if volume_mm3 is not None else 0.0